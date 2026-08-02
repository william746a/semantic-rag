"""Experiment definitions.

An Experiment is a named wiring of stages plus a retriever factory. Adding a new
"concept" to test = add an Experiment here; the harness scores it unchanged.

The named experiments map onto the eval-design section 3 baseline ladder:

| rung | experiment        | isolates                                            |
|------|-------------------|-----------------------------------------------------|
| B0   | flat              | floor: fixed-size chunks, no structure              |
| B1   | baseline          | value of free structure (structural chunking)       |
| B2   | tree              | single discourse-tree retrieval (real prior art)    |
| B3   | spans_no_filter   | multi-label spans for boundaries only, no role use  |
| B4   | role_aware(_llm)  | role-as-filter + multi-vector + path-prefix         |
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from semrag.domains import DomainAdapter
from semrag.domains.vocab import load_vocab
from semrag.interfaces import (
    Annotator,
    Chunker,
    EmbeddingModel,
    EntityExtractor,
    RoleEmbedder,
    SourceParser,
    VectorStore,
)
from semrag.llm import build_llm_client
from semrag.model import IngestArtifacts
from semrag.query.classifier import HeuristicQueryClassifier
from semrag.query.classifier_llm import LLMQueryClassifier
from semrag.query.join import GatePreferenceJoin
from semrag.query.join_facet import CompositionJoin
from semrag.query.retriever import PlainRetriever, RetrievalResult, RoleAwareRetriever
from semrag.query.retriever_temporal import TemporalRetriever
from semrag.query.retriever_tree import TreeRetriever
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.annotator_llm import LLMAnnotator
from semrag.stages.chunker_flat import FlatChunker
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.chunker_structural import StructuralChunker
from semrag.stages.chunker_tree import TreeChunker
from semrag.stages.edges import EdgeBuilder
from semrag.stages.embedder_path_prefixed import PathPrefixedEmbedder
from semrag.stages.embedder_plain import PlainEmbedder
from semrag.stages.embedder_tree import TreeEmbedder
from semrag.stages.entity_llm import LLMEntityExtractor
from semrag.stages.entity_vocab import VocabEntityExtractor
from semrag.stages.facets import BundleExtractor
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stages.temporalizer import Temporalizer
from semrag.stores.sqlite_graph import SQLiteGraphStore
from semrag.stores.temporal import TemporalIndex


class Retriever(Protocol):
    def retrieve(self, query: str, k: int) -> RetrievalResult: ...


RetrieverFactory = Callable[
    [EmbeddingModel, VectorStore, DomainAdapter, IngestArtifacts], Retriever
]


@dataclass(frozen=True)
class Experiment:
    name: str
    parser: SourceParser
    annotator: Annotator | None
    chunker: Chunker
    embedder: RoleEmbedder
    build_retriever: RetrieverFactory
    # Pipeline B (optional): when both are set, the harness runs entity extraction
    # per doc into the graph during ingest; the retriever factory closes over the
    # same graph instance for the query-time join.
    entity_extractor: EntityExtractor | None = None
    graph: SQLiteGraphStore | None = None
    # Binding (DECISIONS 0011): when set with a graph, the harness extracts
    # FacetBundles per doc into the bundle tables during ingest.
    bundle_extractor: BundleExtractor | None = None
    # Temporal design (optional): the temporalizer stamps chunks post-chunking; the
    # edge builder + temporal index are populated by the harness after ingest and
    # shared with the retriever through the same closure pattern as the graph.
    temporalizer: Temporalizer | None = None
    edge_builder: EdgeBuilder | None = None
    temporal_index: TemporalIndex | None = None


def _flat(domain: DomainAdapter) -> Experiment:
    """B0: plain-RAG floor. Fixed-size word windows, no structure, no roles."""
    return Experiment(
        name="flat",
        parser=MarkdownParser(),
        annotator=None,
        chunker=FlatChunker(),
        embedder=PlainEmbedder(),
        build_retriever=lambda model, store, _domain, _art: PlainRetriever(model, store),
    )


def _baseline(domain: DomainAdapter) -> Experiment:
    """B1: structural chunking, plain embedding, plain search."""
    return Experiment(
        name="baseline",
        parser=MarkdownParser(),
        annotator=None,
        chunker=StructuralChunker(),
        embedder=PlainEmbedder(),
        build_retriever=lambda model, store, _domain, _art: PlainRetriever(model, store),
    )


def _tree(domain: DomainAdapter) -> Experiment:
    """B2: single-tree dual selection (DISRetrieval-style prior-art baseline)."""
    return Experiment(
        name="tree",
        parser=MarkdownParser(),
        annotator=None,
        chunker=TreeChunker(),
        embedder=TreeEmbedder(),
        build_retriever=lambda model, store, _domain, art: TreeRetriever(model, store, art),
    )


def _spans_no_filter(domain: DomainAdapter) -> Experiment:
    """B3: spans constrain chunk boundaries but retrieval never uses roles."""
    return Experiment(
        name="spans_no_filter",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PlainEmbedder(),
        build_retriever=lambda model, store, _domain, _art: PlainRetriever(model, store),
    )


def _role_aware(domain: DomainAdapter) -> Experiment:
    """B4: role-as-filter + multi-vector-per-role + path-prefix (heuristic stages)."""
    return Experiment(
        name="role_aware",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model, store, HeuristicQueryClassifier(dom)
        ),
    )


def _role_aware_llm(domain: DomainAdapter) -> Experiment:
    """B4 with the LLM annotator + LLM query classifier (DECISIONS T004).

    Same chunker/embedder wiring as role_aware so the two experiments isolate the
    heuristic-vs-LLM stage swap. Requires an OpenRouter key; completions are
    disk-cached so repeated runs are free.
    """
    llm = build_llm_client()
    return Experiment(
        name="role_aware_llm",
        parser=MarkdownParser(),
        annotator=LLMAnnotator(domain, llm),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model, store, LLMQueryClassifier(dom, llm)
        ),
    )


def _role_aware_llm_classifier_only(domain: DomainAdapter) -> Experiment:
    """B4 with heuristic annotator + LLM query classifier.

    Isolates the OpenRouter classifier contribution without changing the index-side
    annotator. The decision report's Q4 finding (classifier accuracy jumps while
    retrieval regresses under the full LLM swap) is only interpretable once this
    mixed rung exists in the registry, not only in a notebook.
    """
    llm = build_llm_client()
    return Experiment(
        name="role_aware_llm_classifier_only",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model, store, LLMQueryClassifier(dom, llm)
        ),
    )


def _role_aware_llm_classifier_abstain(domain: DomainAdapter) -> Experiment:
    """role_aware_llm_classifier_only, plus the abstention instruction.

    The pair is the whole experiment: FINDINGS §2.6 measured the model-backed classifier
    firing on 19 of the 21 queries whose correct answer is "none", losing 0.084 while
    being 4.5x more accurate. Everything except the system prompt is identical, so a
    difference between these two rungs is the abstention instruction and nothing else.
    """
    llm = build_llm_client()
    return Experiment(
        name="role_aware_llm_classifier_abstain",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model, store, LLMQueryClassifier(dom, llm, abstain=True)
        ),
    )


def _role_aware_llm_annotator_only(domain: DomainAdapter) -> Experiment:
    """B4 with LLM annotator + heuristic query classifier.

    Isolates the index-side annotator contribution. If this rung underperforms
    heuristic role_aware while classifier_only improves, invest in annotation
    calibration rather than replacing the whole pipeline with LLM stages.
    """
    llm = build_llm_client()
    return Experiment(
        name="role_aware_llm_annotator_only",
        parser=MarkdownParser(),
        annotator=LLMAnnotator(domain, llm),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model, store, HeuristicQueryClassifier(dom)
        ),
    )


def _full_join(domain: DomainAdapter) -> Experiment:
    """B4 + Pipeline B: vocab entity extraction -> graph -> gate/preference join."""
    vocab = load_vocab(domain.name)
    graph = SQLiteGraphStore()
    return Experiment(
        name="full_join",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        entity_extractor=VocabEntityExtractor(vocab),
        graph=graph,
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model,
            store,
            HeuristicQueryClassifier(dom, vocab=vocab),
            join=GatePreferenceJoin(graph, vocab),
        ),
    )


def _facet_join_variant(name: str, *, recall: bool) -> Callable[[DomainAdapter], Experiment]:
    """B5: full_join + bound facets (DECISIONS 0011, MISSION section 2).

    Identical wiring to full_join plus a BundleExtractor at ingest and a CompositionJoin
    wrapped around the gate/preference join, so it isolates exactly one thing: whether
    binding facets into episodes and aggregating over them answers compositional needs
    that categorical presence cannot.

    `recall` decides whether the bundle store is also a candidate source. With it off
    (`facet_join_no_recall`) composition can only stratify what similarity returned,
    which is what the rung was until 2026-08-02.
    """

    def build(domain: DomainAdapter) -> Experiment:
        vocab = load_vocab(domain.name)
        graph = SQLiteGraphStore()
        return Experiment(
            name=name,
            parser=MarkdownParser(),
            annotator=HeuristicAnnotator(domain, vocab=vocab),
            chunker=RoleAwareChunker(),
            embedder=PathPrefixedEmbedder(),
            entity_extractor=VocabEntityExtractor(vocab),
            bundle_extractor=BundleExtractor(vocab),
            graph=graph,
            build_retriever=lambda model, store, dom, art: RoleAwareRetriever(
                model,
                store,
                HeuristicQueryClassifier(dom, vocab=vocab),
                join=CompositionJoin(
                    graph,
                    inner=GatePreferenceJoin(graph, vocab),
                    # The QueryJoin protocol carries no artifacts, so the locator is
                    # closed over here rather than widening the protocol for every join.
                    locate=art.chunk_covering if recall else None,
                ),
            ),
        )

    return build


def _full_join_llm(domain: DomainAdapter) -> Experiment:
    """full_join with every model-backed stage swapped to the LLM (DECISIONS T004)."""
    vocab = load_vocab(domain.name)
    graph = SQLiteGraphStore()
    llm = build_llm_client()
    return Experiment(
        name="full_join_llm",
        parser=MarkdownParser(),
        annotator=LLMAnnotator(domain, llm),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        entity_extractor=LLMEntityExtractor(domain, vocab, llm),
        graph=graph,
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model,
            store,
            LLMQueryClassifier(dom, llm, vocab=vocab),
            join=GatePreferenceJoin(graph, vocab),
        ),
    )


def _full_join_llm_classifier_only(domain: DomainAdapter) -> Experiment:
    """full_join with heuristic annotator/extractor + LLM query classifier."""
    vocab = load_vocab(domain.name)
    graph = SQLiteGraphStore()
    llm = build_llm_client()
    return Experiment(
        name="full_join_llm_classifier_only",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        entity_extractor=VocabEntityExtractor(vocab),
        graph=graph,
        build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
            model,
            store,
            LLMQueryClassifier(dom, llm, vocab=vocab),
            join=GatePreferenceJoin(graph, vocab),
        ),
    )


def _temporal_min(domain: DomainAdapter) -> Experiment:
    """Temporal design Phase 1: semantic anchoring + chronological reorder only."""
    index = TemporalIndex()
    return Experiment(
        name="temporal_min",
        parser=MarkdownParser(),
        annotator=None,
        chunker=StructuralChunker(),
        embedder=PlainEmbedder(),
        temporalizer=Temporalizer(),
        temporal_index=index,
        build_retriever=lambda model, store, _domain, art: TemporalRetriever(
            model, store, art, index, expand=False, complementarity=False
        ),
    )


def _temporal_full(domain: DomainAdapter) -> Experiment:
    """All four temporal stages: anchor -> expand -> complementarity -> reorder.

    Entity extraction feeds both the topical reinforces/extends edges and the
    temporal index's topic filter (the Pipeline B / temporal synergy).
    """
    vocab = load_vocab(domain.name)
    graph = SQLiteGraphStore()
    index = TemporalIndex()
    return Experiment(
        name="temporal_full",
        parser=MarkdownParser(),
        annotator=None,
        chunker=StructuralChunker(),
        embedder=PlainEmbedder(),
        entity_extractor=VocabEntityExtractor(vocab),
        graph=graph,
        temporalizer=Temporalizer(),
        edge_builder=EdgeBuilder(),
        temporal_index=index,
        build_retriever=lambda model, store, _domain, art: TemporalRetriever(
            model, store, art, index, graph
        ),
    )


def _temporal_full_llm(domain: DomainAdapter) -> Experiment:
    """temporal_full with the LLM pairwise reinforces/extends judge (design 5.1
    option 3): catches paraphrase duplicates the cosine heuristic misses."""
    vocab = load_vocab(domain.name)
    graph = SQLiteGraphStore()
    index = TemporalIndex()
    return Experiment(
        name="temporal_full_llm",
        parser=MarkdownParser(),
        annotator=None,
        chunker=StructuralChunker(),
        embedder=PlainEmbedder(),
        entity_extractor=VocabEntityExtractor(vocab),
        graph=graph,
        temporalizer=Temporalizer(),
        # Looser candidate gate than the heuristic build: the judge is accurate, so
        # borderline paraphrase pairs are worth the (cached) calls.
        edge_builder=EdgeBuilder(llm=build_llm_client(), candidate_cosine=0.70),
        temporal_index=index,
        build_retriever=lambda model, store, _domain, art: TemporalRetriever(
            model, store, art, index, graph
        ),
    )


_BUILDERS: dict[str, Callable[[DomainAdapter], Experiment]] = {
    "flat": _flat,
    "baseline": _baseline,
    "tree": _tree,
    "spans_no_filter": _spans_no_filter,
    "role_aware": _role_aware,
    "role_aware_llm": _role_aware_llm,
    "role_aware_llm_classifier_only": _role_aware_llm_classifier_only,
    "role_aware_llm_classifier_abstain": _role_aware_llm_classifier_abstain,
    "role_aware_llm_annotator_only": _role_aware_llm_annotator_only,
    "full_join": _full_join,
    "facet_join": _facet_join_variant("facet_join", recall=True),
    "facet_join_no_recall": _facet_join_variant("facet_join_no_recall", recall=False),
    "full_join_llm": _full_join_llm,
    "full_join_llm_classifier_only": _full_join_llm_classifier_only,
    "temporal_min": _temporal_min,
    "temporal_full": _temporal_full,
    "temporal_full_llm": _temporal_full_llm,
}

# Mixed-stage OpenRouter isolations: classifier vs annotator contribution.
LLM_ISOLATION = (
    "role_aware",
    "role_aware_llm_classifier_only",
    "role_aware_llm_annotator_only",
    "role_aware_llm",
)

# Abstention (ROADMAP §4 item 3): heuristic floor, model-backed classifier, and the same
# classifier told that an empty role list is the expected answer. Needs OPENROUTER_KEY.
CLASSIFIER_ABSTENTION = (
    "role_aware",
    "role_aware_llm_classifier_only",
    "role_aware_llm_classifier_abstain",
)

# The eval-design section 3 ladder, in rung order (B4 shown with heuristic stages).
LADDER = ("flat", "baseline", "tree", "spans_no_filter", "role_aware")


def register_experiment(name: str, builder: Callable[[DomainAdapter], Experiment]) -> None:
    """Register a new experiment wiring so the harness can run it by name."""
    _BUILDERS[name] = builder


def build_experiment(name: str, domain: DomainAdapter) -> Experiment:
    if name not in _BUILDERS:
        raise KeyError(f"Unknown experiment {name!r}. Known: {sorted(_BUILDERS)}")
    return _BUILDERS[name](domain)


def list_experiments() -> list[str]:
    return sorted(_BUILDERS)
