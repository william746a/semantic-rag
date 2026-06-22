"""Run an experiment end-to-end over a domain and score it against the golden set.

Ingest (parse -> annotate -> chunk -> embed -> store) then retrieve per golden query,
map hits to a ranked, deduplicated doc list, and compute metrics. Relevance is at the
doc level so it is stable across runs (chunk ids are random per run).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import structlog

from semrag.domains import get_domain
from semrag.embedding import build_embedding_model
from semrag.eval import metrics
from semrag.eval.loader import load_corpus, load_golden
from semrag.experiments import build_experiment
from semrag.interfaces import EmbeddingModel
from semrag.settings import load_settings
from semrag.stores import LocalVectorStore

log = structlog.get_logger(__name__)


@dataclass
class QueryScore:
    query: str
    roles: tuple[str, ...]
    recall: float
    rr: float
    ndcg: float
    ranked_docs: list[str]
    relevant_docs: list[str]


@dataclass
class ExperimentResult:
    name: str
    domain: str
    k: int
    embedding_backend: str
    num_docs: int
    num_vectors: int
    recall_at_k: float = 0.0
    mrr: float = 0.0
    ndcg_at_k: float = 0.0
    boosted_hits: int = 0
    per_query: list[QueryScore] = field(default_factory=list)


def build_index(
    name: str,
    domain_name: str,
    model: EmbeddingModel,
) -> tuple[LocalVectorStore, int]:
    """Ingest a domain's corpus under one experiment; return (store, num_docs)."""
    domain = get_domain(domain_name)
    experiment = build_experiment(name, domain)
    store = LocalVectorStore()
    raw_docs = load_corpus(domain_name)
    for raw in raw_docs:
        doc = experiment.parser.parse(raw.doc_id, raw.source_text, doc_type=domain_name)
        spans = experiment.annotator.annotate(doc) if experiment.annotator else []
        chunks = experiment.chunker.chunk(doc, spans)
        vectors = experiment.embedder.embed(doc, chunks, model)
        store.add(vectors)
    return store, len(raw_docs)


def run_experiment(
    name: str,
    domain_name: str,
    k: int | None = None,
    *,
    model: EmbeddingModel | None = None,
) -> ExperimentResult:
    settings = load_settings()
    k = k or settings.top_k
    domain = get_domain(domain_name)
    model = model or build_embedding_model(settings)
    experiment = build_experiment(name, domain)

    store, num_docs = build_index(name, domain_name, model)
    retriever = experiment.build_retriever(model, store, domain)
    golden = load_golden(domain_name)

    result = ExperimentResult(
        name=name,
        domain=domain_name,
        k=k,
        embedding_backend=model.name,
        num_docs=num_docs,
        num_vectors=len(store),
    )

    for gq in golden:
        out = retriever.retrieve(gq.query, k)
        ranked_docs = _dedup_docs([h.doc_id for h in out.hits])
        relevant = set(gq.relevant_docs)
        result.per_query.append(
            QueryScore(
                query=gq.query,
                roles=out.roles,
                recall=metrics.recall_at_k(ranked_docs, relevant, k),
                rr=metrics.reciprocal_rank(ranked_docs, relevant),
                ndcg=metrics.ndcg_at_k(ranked_docs, relevant, k),
                ranked_docs=ranked_docs,
                relevant_docs=list(gq.relevant_docs),
            )
        )
        result.boosted_hits += sum(1 for a in out.audit if a.get("boosted"))

    n = len(result.per_query)
    if n:
        result.recall_at_k = sum(q.recall for q in result.per_query) / n
        result.mrr = sum(q.rr for q in result.per_query) / n
        result.ndcg_at_k = sum(q.ndcg for q in result.per_query) / n

    log.info(
        "experiment_done",
        experiment=name,
        domain=domain_name,
        recall_at_k=round(result.recall_at_k, 3),
        mrr=round(result.mrr, 3),
        ndcg_at_k=round(result.ndcg_at_k, 3),
    )
    return result


def run_many(names: list[str], domain_name: str, k: int | None = None) -> list[ExperimentResult]:
    # Share one embedding model across experiments (avoids reloading the ST model).
    model = build_embedding_model(load_settings())
    return [run_experiment(n, domain_name, k, model=model) for n in names]


def _dedup_docs(doc_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    ranked: list[str] = []
    for d in doc_ids:
        if d not in seen:
            seen.add(d)
            ranked.append(d)
    return ranked
