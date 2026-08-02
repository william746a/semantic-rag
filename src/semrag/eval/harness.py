"""Run an experiment end-to-end over a domain and score it against the golden set.

Ingest (parse -> annotate -> chunk -> embed -> store) then retrieve per golden query,
map hits to a ranked, deduplicated doc list, and compute metrics. Relevance is at the
doc level so it is stable across runs (chunk ids are random per run).

Stratified scoring (eval-design sections 4-5): queries may carry an axis-alignment
bucket (A0-A5), gold roles, and gold evidence texts. Role metrics and classifier
accuracy are computed per query and aggregated per bucket - never only pooled.
A fixed word budget can cap retrieved context so rungs with different chunk sizes
compare fairly (eval-design section 3).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import structlog

from semrag.domains import get_domain
from semrag.embedding import build_embedding_model
from semrag.eval import metrics
from semrag.eval.loader import GoldenQuery, load_corpus, load_duplicate_clusters, load_golden
from semrag.eval.metrics import ChunkMetricMode
from semrag.experiments import Experiment, build_experiment
from semrag.interfaces import EmbeddingModel
from semrag.model import IngestArtifacts, SearchHit
from semrag.settings import load_settings
from semrag.stores import LocalVectorStore

log = structlog.get_logger(__name__)


@dataclass
class QueryScore:
    query: str
    roles: tuple[str, ...]  # classifier-predicted roles (logged per query)
    bucket: str | None
    recall: float
    rr: float
    ndcg: float
    ranked_docs: list[str]
    relevant_docs: list[str]
    role_precision: float | None = None  # only for queries with gold_roles
    role_recall: float | None = None
    classifier_acc: float | None = None
    span_f1: float | None = None  # only for queries with relevant_texts
    order_tau: float | None = None  # only for chronological queries
    redundancy: float | None = None  # only when the domain has duplicate clusters
    # Chunk-level scoring against gold evidence spans. Only for queries with
    # relevant_texts, and the only metrics stated at the granularity A3 is about.
    chunk_ndcg: float | None = None
    chunk_recall: float | None = None
    chunk_precision: float | None = None
    # The same two under the pre-DECISIONS-0012 binary metric, always computed, so a
    # conclusion that moves can be attributed to the change or to the instrument.
    chunk_ndcg_overlap: float | None = None
    chunk_recall_overlap: float | None = None


@dataclass
class BucketScore:
    bucket: str
    n: int = 0
    recall_at_k: float = 0.0
    mrr: float = 0.0
    ndcg_at_k: float = 0.0
    role_precision: float | None = None
    role_recall: float | None = None
    classifier_acc: float | None = None
    chunk_ndcg: float | None = None
    chunk_recall: float | None = None
    chunk_precision: float | None = None
    chunk_ndcg_overlap: float | None = None
    chunk_recall_overlap: float | None = None


@dataclass
class ExperimentResult:
    name: str
    domain: str
    k: int
    embedding_backend: str
    num_docs: int
    num_vectors: int
    budget_words: int | None = None
    recall_at_k: float = 0.0
    mrr: float = 0.0
    ndcg_at_k: float = 0.0
    role_precision: float | None = None
    role_recall: float | None = None
    classifier_acc: float | None = None
    span_f1: float | None = None
    order_tau: float | None = None
    redundancy: float | None = None
    chunk_ndcg: float | None = None
    chunk_recall: float | None = None
    chunk_precision: float | None = None
    chunk_ndcg_overlap: float | None = None
    chunk_recall_overlap: float | None = None
    # Which grading the headline chunk metrics used (DECISIONS 0012).
    chunk_metric: str = "coverage"
    # Mean chunk size in words. ROADMAP section 3.4: any table mixing chunkers must print
    # this beside chunk_ndcg, because chunk size is the confound the metric had to fix.
    mean_chunk_words: float = 0.0
    # Multi-role indexing is only exercised when chunks carry more than one role.
    # Reported so a run cannot silently claim the multi-vector design while emitting
    # exactly one vector per chunk (the pre-DECISIONS-0009 failure).
    mean_roles_per_chunk: float = 0.0
    multi_role_chunk_share: float = 0.0
    boosted_hits: int = 0
    # False-negative cost asymmetry (eval-design section 5): queries where the join
    # audit shows a RELEVANT doc dropped/outranked out of top-k. Tracked separately.
    relevant_drops: int = 0
    per_query: list[QueryScore] = field(default_factory=list)
    per_bucket: dict[str, BucketScore] = field(default_factory=dict)


def build_index(
    experiment: Experiment | str,
    domain_name: str,
    model: EmbeddingModel,
) -> tuple[LocalVectorStore, IngestArtifacts]:
    """Ingest a domain's corpus under one experiment; return (store, artifacts).

    Accepts an Experiment instance (so stateful pieces like the Pipeline B graph are
    shared with the caller's retriever) or a name for one-off use.
    """
    domain = get_domain(domain_name)
    if isinstance(experiment, str):
        experiment = build_experiment(experiment, domain)
    store = LocalVectorStore()
    artifacts = IngestArtifacts()
    for raw in load_corpus(domain_name):
        doc = experiment.parser.parse(raw.doc_id, raw.source_text, doc_type=domain_name)
        spans = experiment.annotator.annotate(doc) if experiment.annotator else []
        chunks = experiment.chunker.chunk(doc, spans)
        if experiment.temporalizer is not None:
            chunks = experiment.temporalizer.annotate(doc, chunks)
        vectors = experiment.embedder.embed(doc, chunks, model)
        store.add(vectors)
        artifacts.add(doc, spans, chunks)
        # Pipeline B: entities once + mention edges into the experiment's graph.
        if experiment.entity_extractor is not None and experiment.graph is not None:
            entities, mentions = experiment.entity_extractor.extract(doc)
            experiment.graph.upsert_entities(entities)
            experiment.graph.add_mentions(mentions)
        # Binding: bundles carry the facet tuples aggregation runs over.
        if experiment.bundle_extractor is not None and experiment.graph is not None:
            experiment.graph.add_bundles(experiment.bundle_extractor.extract(doc))

    # Temporal design layers 2+3: cross-doc structures need the whole corpus.
    if experiment.temporal_index is not None:
        topics: dict[str, set[str]] = {}
        if experiment.edge_builder is not None and experiment.graph is not None:
            topics = experiment.edge_builder.build(artifacts, store, experiment.graph)
        experiment.temporal_index.add(list(artifacts.chunks.values()), topics)
    return store, artifacts


def run_experiment(
    name: str,
    domain_name: str,
    k: int | None = None,
    *,
    model: EmbeddingModel | None = None,
    budget_words: int | None = None,
    chunk_metric: ChunkMetricMode | None = None,
) -> ExperimentResult:
    settings = load_settings()
    k = k or settings.top_k
    chunk_metric = chunk_metric or settings.chunk_metric
    domain = get_domain(domain_name)
    model = model or build_embedding_model(settings)
    experiment = build_experiment(name, domain)

    store, artifacts = build_index(experiment, domain_name, model)
    retriever = experiment.build_retriever(model, store, domain, artifacts)
    golden = load_golden(domain_name)
    clusters = load_duplicate_clusters(domain_name)

    result = ExperimentResult(
        name=name,
        domain=domain_name,
        k=k,
        embedding_backend=model.name,
        num_docs=len(artifacts.docs),
        num_vectors=len(store),
        budget_words=budget_words,
        chunk_metric=chunk_metric,
    )

    for gq in golden:
        out = retriever.retrieve(gq.query, k)
        hits = _apply_budget(out.hits, artifacts, budget_words)
        ranked_docs = _dedup_docs([h.doc_id for h in hits])
        relevant = set(gq.relevant_docs)
        score = QueryScore(
            query=gq.query,
            roles=out.roles,
            bucket=gq.bucket,
            recall=metrics.recall_at_k(ranked_docs, relevant, k),
            rr=metrics.reciprocal_rank(ranked_docs, relevant),
            ndcg=metrics.ndcg_at_k(ranked_docs, relevant, k),
            ranked_docs=ranked_docs,
            relevant_docs=list(gq.relevant_docs),
        )
        _score_roles(score, gq, hits, artifacts, k, chunk_metric, settings.chunk_min_coverage)
        if gq.chronological:
            score.order_tau = metrics.kendall_tau(ranked_docs, gq.relevant_docs)
        if clusters:
            score.redundancy = metrics.redundancy_rate(ranked_docs, clusters)
        result.per_query.append(score)
        result.boosted_hits += sum(1 for a in out.audit if a.get("boosted"))
        # Only join-caused (gate) exclusions count as false negatives; ordinary
        # top-k rank cutoffs (cause="rank") are not the join's doing.
        dropped_relevant = {
            a["dropped"]
            for a in out.audit
            if a.get("dropped") in relevant and a.get("cause") == "gate"
        } - set(ranked_docs)
        if dropped_relevant:
            result.relevant_drops += 1
            log.warning(
                "relevant_doc_dropped",
                query=gq.query,
                docs=sorted(str(d) for d in dropped_relevant),
            )

    _aggregate(result)
    if artifacts.chunks:
        role_counts = [len(c.rhetorical_roles) for c in artifacts.chunks.values()]
        result.mean_roles_per_chunk = sum(role_counts) / len(role_counts)
        result.multi_role_chunk_share = sum(1 for n in role_counts if n > 1) / len(role_counts)
        sizes = [len(artifacts.text_of_chunk(cid).split()) for cid in artifacts.chunks]
        result.mean_chunk_words = sum(sizes) / len(sizes)
    log.info(
        "experiment_done",
        experiment=name,
        domain=domain_name,
        recall_at_k=round(result.recall_at_k, 3),
        mrr=round(result.mrr, 3),
        ndcg_at_k=round(result.ndcg_at_k, 3),
        role_precision=result.role_precision,
    )
    return result


def run_many(
    names: list[str],
    domain_name: str,
    k: int | None = None,
    *,
    budget_words: int | None = None,
    chunk_metric: ChunkMetricMode | None = None,
) -> list[ExperimentResult]:
    # Share one embedding model across experiments (avoids reloading the ST model).
    model = build_embedding_model(load_settings())
    return [
        run_experiment(
            n, domain_name, k, model=model, budget_words=budget_words, chunk_metric=chunk_metric
        )
        for n in names
    ]


def _apply_budget(
    hits: list[SearchHit],
    artifacts: IngestArtifacts,
    budget_words: int | None,
) -> list[SearchHit]:
    """Cap retrieved context at a fixed word budget so rungs compare fairly."""
    if budget_words is None:
        return hits
    kept: list[SearchHit] = []
    used = 0
    for h in hits:
        words = len(artifacts.text_of_chunk(h.chunk_id).split()) if h.chunk_id else 0
        if kept and used + words > budget_words:
            break
        kept.append(h)
        used += words
    return kept


def _score_roles(
    score: QueryScore,
    gq: GoldenQuery,
    hits: list[SearchHit],
    artifacts: IngestArtifacts,
    k: int,
    chunk_metric: ChunkMetricMode = "coverage",
    min_coverage: float = 0.5,
) -> None:
    if gq.gold_roles:
        gold = set(gq.gold_roles)
        retrieved_roles = [artifacts.roles_of_chunk(h.chunk_id) for h in hits]
        score.role_precision = metrics.role_precision(retrieved_roles, gold)
        score.role_recall = metrics.role_recall(retrieved_roles, gold)
        score.classifier_acc = metrics.classifier_accuracy(score.roles, gq.gold_roles)
    if gq.relevant_texts:
        retrieved_text = " ".join(artifacts.text_of_chunk(h.chunk_id) for h in hits)
        score.span_f1 = metrics.token_f1(retrieved_text, [s.text for s in gq.relevant_texts])
        gold_spans = _resolve_gold_spans(gq, artifacts)
        if gold_spans:
            retrieved_spans = [
                (
                    h.doc_id,
                    artifacts.chunks[h.chunk_id].text_ref.start,
                    artifacts.chunks[h.chunk_id].text_ref.end,
                )
                for h in hits
                if h.chunk_id in artifacts.chunks
            ]
            gains = metrics.chunk_relevance(retrieved_spans, gold_spans, chunk_metric)
            floor = min_coverage if chunk_metric == "coverage" else 0.0
            score.chunk_ndcg = metrics.chunk_ndcg_at_k(gains, len(gold_spans), k)
            score.chunk_recall = metrics.chunk_recall_at_k(retrieved_spans, gold_spans, k, floor)
            score.chunk_precision = metrics.chunk_precision_at_k(gains, k)
            # The pre-0012 binary metric alongside, whichever grading is active.
            overlap_gains = metrics.chunk_relevance(retrieved_spans, gold_spans, "overlap")
            score.chunk_ndcg_overlap = metrics.chunk_ndcg_at_k(overlap_gains, len(gold_spans), k)
            score.chunk_recall_overlap = metrics.chunk_recall_at_k(
                retrieved_spans, gold_spans, k, 0.0
            )


def _resolve_gold_spans(gq: GoldenQuery, artifacts: IngestArtifacts) -> list[tuple[str, int, int]]:
    """Locate each gold evidence text inside its document; skip any that no longer match.

    Offsets are resolved here rather than at load time because the loader has no corpus.
    A gold text that has drifted out of the corpus is dropped with a warning rather than
    silently scoring as a miss, so corpus edits surface as data errors.
    """
    out: list[tuple[str, int, int]] = []
    for gold in gq.relevant_texts:
        doc = artifacts.docs.get(gold.doc_id)
        if doc is None:
            continue
        start = doc.source_text.find(gold.text)
        if start < 0:
            log.warning("gold_span_not_found", doc_id=gold.doc_id, text=gold.text[:60])
            continue
        out.append((gold.doc_id, start, start + len(gold.text)))
    return out


def _aggregate(result: ExperimentResult) -> None:
    per = result.per_query
    if not per:
        return
    result.recall_at_k = sum(q.recall for q in per) / len(per)
    result.mrr = sum(q.rr for q in per) / len(per)
    result.ndcg_at_k = sum(q.ndcg for q in per) / len(per)
    result.role_precision = _mean_of([q.role_precision for q in per])
    result.role_recall = _mean_of([q.role_recall for q in per])
    result.classifier_acc = _mean_of([q.classifier_acc for q in per])
    result.span_f1 = _mean_of([q.span_f1 for q in per])
    result.order_tau = _mean_of([q.order_tau for q in per])
    result.redundancy = _mean_of([q.redundancy for q in per])
    result.chunk_ndcg = _mean_of([q.chunk_ndcg for q in per])
    result.chunk_recall = _mean_of([q.chunk_recall for q in per])
    result.chunk_precision = _mean_of([q.chunk_precision for q in per])
    result.chunk_ndcg_overlap = _mean_of([q.chunk_ndcg_overlap for q in per])
    result.chunk_recall_overlap = _mean_of([q.chunk_recall_overlap for q in per])

    for bucket in sorted({q.bucket for q in per if q.bucket}):
        qs = [q for q in per if q.bucket == bucket]
        result.per_bucket[bucket] = BucketScore(
            bucket=bucket,
            n=len(qs),
            recall_at_k=sum(q.recall for q in qs) / len(qs),
            mrr=sum(q.rr for q in qs) / len(qs),
            ndcg_at_k=sum(q.ndcg for q in qs) / len(qs),
            role_precision=_mean_of([q.role_precision for q in qs]),
            role_recall=_mean_of([q.role_recall for q in qs]),
            classifier_acc=_mean_of([q.classifier_acc for q in qs]),
            chunk_ndcg=_mean_of([q.chunk_ndcg for q in qs]),
            chunk_recall=_mean_of([q.chunk_recall for q in qs]),
            chunk_precision=_mean_of([q.chunk_precision for q in qs]),
            chunk_ndcg_overlap=_mean_of([q.chunk_ndcg_overlap for q in qs]),
            chunk_recall_overlap=_mean_of([q.chunk_recall_overlap for q in qs]),
        )


def _mean_of(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _dedup_docs(doc_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    ranked: list[str] = []
    for d in doc_ids:
        if d not in seen:
            seen.add(d)
            ranked.append(d)
    return ranked
