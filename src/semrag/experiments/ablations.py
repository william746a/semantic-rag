"""Ablation experiment groups (eval-design section 6).

Each group is a set of experiment wirings differing in exactly one toggle, run by
`semrag ablate <group>` through the unchanged harness:

- roles (recruiting): multi-label vs forced single-parent (6.1), path-prefix
  on/off (6.2), annotator confidence gating (6.3). The annotator quality sweep
  (6.4) is the existing role_aware vs role_aware_llm pair.
- join (recruiting): hybrid vs uniform-hard vs all-soft categorical constraints
  (6.5) - watch rel_drops for the false-negative cost of hard filtering.
- reinforce (incidents): reinforces-threshold sweep for the complementarity
  filter (temporal design open question 4) - watch redundancy vs recall.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from semrag.domains import DomainAdapter
from semrag.domains.base import Rule
from semrag.domains.vocab import load_vocab
from semrag.experiments.registry import (
    CLASSIFIER_ABSTENTION,
    Experiment,
    register_experiment,
)
from semrag.query.classifier import HeuristicQueryClassifier
from semrag.query.join import GatePreferenceJoin
from semrag.query.retriever import RoleAwareRetriever
from semrag.query.retriever_temporal import TemporalRetriever
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.chunker_structural import StructuralChunker
from semrag.stages.edges import EdgeBuilder
from semrag.stages.embedder_path_prefixed import PathPrefixedEmbedder
from semrag.stages.embedder_plain import PlainEmbedder
from semrag.stages.entity_vocab import VocabEntityExtractor
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stages.temporalizer import Temporalizer
from semrag.stores.sqlite_graph import SQLiteGraphStore
from semrag.stores.temporal import TemporalIndex


def _role_variant(
    name: str,
    *,
    single_role: bool = False,
    min_confidence: float = 0.0,
    use_prefix: bool = True,
    multi_label: bool = True,
    use_mentions: bool = True,
) -> Callable[[DomainAdapter], Experiment]:
    def build(domain: DomainAdapter) -> Experiment:
        return Experiment(
            name=name,
            parser=MarkdownParser(),
            annotator=HeuristicAnnotator(
                domain,
                multi_label=multi_label,
                vocab=load_vocab(domain.name) if use_mentions else None,
            ),
            chunker=RoleAwareChunker(single_role=single_role, min_confidence=min_confidence),
            embedder=PathPrefixedEmbedder(use_prefix=use_prefix),
            build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
                model, store, HeuristicQueryClassifier(dom)
            ),
        )

    return build


# The pre-2026-08-02 recruiting query cues, kept verbatim as the off-switch for the
# morphology fix (FINDINGS section 0.6). Written this way, `proficien\b` and `responsib\b`
# could never match a word, and `skill\b` / `require\b` missed every plural and past
# participle, so 25 of 31 role-targeted queries predicted no role at all. Restoring them
# is the only way to attribute a change to the cues rather than to everything else.
_LEGACY_RECRUITING_CUES = (
    (r"\b(achieve|accomplish|impact|results|track record|delivered)\b", "Evidence", 0.7),
    (r"\b(skill|tech|stack|tool|language|framework|proficien)\b", "Skill", 0.7),
    (r"\b(require|must have|need|looking for|responsib)\b", "Requirement", 0.7),
    (r"\b(summary|overview|who is|profile)\b", "Summary", 0.6),
)


def _legacy_cue_variant(name: str) -> Callable[[DomainAdapter], Experiment]:
    """role_aware with the pre-fix query cues; identical in every other respect."""

    def build(domain: DomainAdapter) -> Experiment:
        legacy = replace(
            domain,
            query_role_rules=tuple(
                Rule.of(p, tag, conf) for p, tag, conf in _LEGACY_RECRUITING_CUES
            ),
        )
        return Experiment(
            name=name,
            parser=MarkdownParser(),
            annotator=HeuristicAnnotator(domain, vocab=load_vocab(domain.name)),
            chunker=RoleAwareChunker(),
            embedder=PathPrefixedEmbedder(),
            build_retriever=lambda model, store, _dom, _art: RoleAwareRetriever(
                model, store, HeuristicQueryClassifier(legacy)
            ),
        )

    return build


def _join_variant(name: str, mode: str) -> Callable[[DomainAdapter], Experiment]:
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
            graph=graph,
            build_retriever=lambda model, store, dom, _art: RoleAwareRetriever(
                model,
                store,
                HeuristicQueryClassifier(dom, vocab=vocab),
                join=GatePreferenceJoin(graph, vocab, mode=mode),
            ),
        )

    return build


def _reinforce_variant(name: str, threshold: float) -> Callable[[DomainAdapter], Experiment]:
    def build(domain: DomainAdapter) -> Experiment:
        vocab = load_vocab(domain.name)
        graph = SQLiteGraphStore()
        index = TemporalIndex()
        return Experiment(
            name=name,
            parser=MarkdownParser(),
            annotator=None,
            chunker=StructuralChunker(),
            embedder=PlainEmbedder(),
            entity_extractor=VocabEntityExtractor(vocab),
            graph=graph,
            temporalizer=Temporalizer(),
            edge_builder=EdgeBuilder(reinforce_cosine=threshold, entity_overlap=0.5),
            temporal_index=index,
            build_retriever=lambda model, store, _domain, art: TemporalRetriever(
                model, store, art, index, graph
            ),
        )

    return build


GROUPS: dict[str, tuple[str, list[str]]] = {
    # group -> (default domain, experiment names in comparison order)
    "roles": (
        "recruiting",
        ["role_aware", "role_single", "role_no_prefix", "role_conf_gate", "role_legacy_cues"],
    ),
    # DECISIONS 0009: isolate the two halves of multi-role annotation. `role_single_label`
    # restores the pre-0009 argmax annotator; `role_no_mentions` keeps multi-label rules
    # but drops demonstrated-role detection. Both must be run to attribute any gain.
    "multilabel": (
        "recruiting",
        ["role_aware", "role_single_label", "role_no_mentions", "role_single"],
    ),
    # Confidence calibration sweep (handoff Q5): same wiring, only the chunker
    # confidence gate changes. Pair with eval.calibration threshold_sweep.
    "confidence": (
        "recruiting",
        ["role_conf_000", "role_conf_050", "role_conf_065", "role_conf_080"],
    ),
    "join": ("recruiting", ["join_hybrid", "join_hard", "join_soft"]),
    # ROADMAP section 4 item 3. Needs OPENROUTER_KEY; the other groups are offline.
    "classifier": ("recruiting", list(CLASSIFIER_ABSTENTION)),
    # ROADMAP section 4 item 2: is the bundle store a candidate source or only a
    # re-ranker? Watch A6, and watch chunk_prec on A0-A5 for the precision cost.
    "composition": ("recruiting", ["full_join", "facet_join_no_recall", "facet_join"]),
    "reinforce": (
        "incidents",
        ["reinforce_080", "reinforce_085", "reinforce_088", "reinforce_092", "reinforce_097"],
    ),
}


def register_ablations() -> None:
    register_experiment("role_legacy_cues", _legacy_cue_variant("role_legacy_cues"))
    register_experiment("role_single", _role_variant("role_single", single_role=True))
    register_experiment("role_single_label", _role_variant("role_single_label", multi_label=False))
    register_experiment("role_no_mentions", _role_variant("role_no_mentions", use_mentions=False))
    register_experiment("role_no_prefix", _role_variant("role_no_prefix", use_prefix=False))
    register_experiment("role_conf_gate", _role_variant("role_conf_gate", min_confidence=0.65))
    register_experiment("role_conf_000", _role_variant("role_conf_000", min_confidence=0.0))
    register_experiment("role_conf_050", _role_variant("role_conf_050", min_confidence=0.5))
    register_experiment("role_conf_065", _role_variant("role_conf_065", min_confidence=0.65))
    register_experiment("role_conf_080", _role_variant("role_conf_080", min_confidence=0.8))
    register_experiment("join_hybrid", _join_variant("join_hybrid", "hybrid"))
    register_experiment("join_hard", _join_variant("join_hard", "hard"))
    register_experiment("join_soft", _join_variant("join_soft", "soft"))
    register_experiment("reinforce_080", _reinforce_variant("reinforce_080", 0.80))
    register_experiment("reinforce_085", _reinforce_variant("reinforce_085", 0.85))
    register_experiment("reinforce_088", _reinforce_variant("reinforce_088", 0.88))
    register_experiment("reinforce_092", _reinforce_variant("reinforce_092", 0.92))
    register_experiment("reinforce_097", _reinforce_variant("reinforce_097", 0.97))
