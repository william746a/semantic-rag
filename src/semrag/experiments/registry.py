"""Experiment definitions.

An Experiment is a named wiring of stages plus a retriever factory. Adding a new
"concept" to test = add an Experiment here; the harness scores it unchanged.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from semrag.domains import DomainAdapter
from semrag.interfaces import (
    Annotator,
    Chunker,
    EmbeddingModel,
    RoleEmbedder,
    SourceParser,
    VectorStore,
)
from semrag.llm import build_llm_client
from semrag.query.classifier import HeuristicQueryClassifier
from semrag.query.classifier_llm import LLMQueryClassifier
from semrag.query.retriever import PlainRetriever, RetrievalResult, RoleAwareRetriever
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.annotator_llm import LLMAnnotator
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.chunker_structural import StructuralChunker
from semrag.stages.embedder_path_prefixed import PathPrefixedEmbedder
from semrag.stages.embedder_plain import PlainEmbedder
from semrag.stages.parser_markdown import MarkdownParser


class Retriever(Protocol):
    def retrieve(self, query: str, k: int) -> RetrievalResult: ...


@dataclass(frozen=True)
class Experiment:
    name: str
    parser: SourceParser
    annotator: Annotator | None
    chunker: Chunker
    embedder: RoleEmbedder
    build_retriever: Callable[[EmbeddingModel, VectorStore, DomainAdapter], Retriever]


def _baseline(domain: DomainAdapter) -> Experiment:
    return Experiment(
        name="baseline",
        parser=MarkdownParser(),
        annotator=None,
        chunker=StructuralChunker(),
        embedder=PlainEmbedder(),
        build_retriever=lambda model, store, _domain: PlainRetriever(model, store),
    )


def _role_aware(domain: DomainAdapter) -> Experiment:
    return Experiment(
        name="role_aware",
        parser=MarkdownParser(),
        annotator=HeuristicAnnotator(domain),
        chunker=RoleAwareChunker(),
        embedder=PathPrefixedEmbedder(),
        build_retriever=lambda model, store, dom: RoleAwareRetriever(
            model, store, HeuristicQueryClassifier(dom)
        ),
    )


def _role_aware_llm(domain: DomainAdapter) -> Experiment:
    """role_aware with the LLM annotator + LLM query classifier (DECISIONS T004).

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
        build_retriever=lambda model, store, dom: RoleAwareRetriever(
            model, store, LLMQueryClassifier(dom, llm)
        ),
    )


_BUILDERS: dict[str, Callable[[DomainAdapter], Experiment]] = {
    "baseline": _baseline,
    "role_aware": _role_aware,
    "role_aware_llm": _role_aware_llm,
}


def register_experiment(name: str, builder: Callable[[DomainAdapter], Experiment]) -> None:
    """Register a new experiment wiring so the harness can run it by name."""
    _BUILDERS[name] = builder


def build_experiment(name: str, domain: DomainAdapter) -> Experiment:
    if name not in _BUILDERS:
        raise KeyError(f"Unknown experiment {name!r}. Known: {sorted(_BUILDERS)}")
    return _BUILDERS[name](domain)


def list_experiments() -> list[str]:
    return sorted(_BUILDERS)
