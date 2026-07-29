"""Gap-closing ablation tests: confidence sweep, path-prefix, reinforce thresholds."""

from __future__ import annotations

import pytest

from semrag.domains import get_domain
from semrag.experiments import build_experiment
from semrag.experiments.ablations import GROUPS, register_ablations
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.edges import EdgeBuilder
from semrag.stages.embedder_path_prefixed import PathPrefixedEmbedder

register_ablations()


@pytest.fixture(autouse=True)
def _hashing_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")


def test_confidence_and_reinforce_groups_registered() -> None:
    assert "confidence" in GROUPS
    assert "reinforce" in GROUPS
    domain_r = get_domain("recruiting")
    for name in GROUPS["confidence"][1]:
        assert build_experiment(name, domain_r).name == name
    domain_i = get_domain("incidents")
    for name in GROUPS["reinforce"][1]:
        assert build_experiment(name, domain_i).name == name


def test_confidence_sweep_raises_min_confidence() -> None:
    """role_conf_* experiments must wire increasing chunker confidence gates."""
    domain = get_domain("recruiting")
    thresholds = {
        "role_conf_000": 0.0,
        "role_conf_050": 0.5,
        "role_conf_065": 0.65,
        "role_conf_080": 0.8,
    }
    for name, expected in thresholds.items():
        exp = build_experiment(name, domain)
        assert isinstance(exp.chunker, RoleAwareChunker)
        assert exp.chunker._min_confidence == expected  # noqa: SLF001


def test_role_no_prefix_disables_path_prefix() -> None:
    domain = get_domain("recruiting")
    prefixed = build_experiment("role_aware", domain)
    bare = build_experiment("role_no_prefix", domain)
    assert isinstance(prefixed.embedder, PathPrefixedEmbedder)
    assert isinstance(bare.embedder, PathPrefixedEmbedder)
    assert prefixed.embedder._use_prefix is True  # noqa: SLF001
    assert bare.embedder._use_prefix is False  # noqa: SLF001


def test_reinforce_thresholds_are_monotonic() -> None:
    """Lower reinforce_cosine should mark more pairs as reinforces (more aggressive)."""
    domain = get_domain("incidents")
    thresholds = []
    for name in GROUPS["reinforce"][1]:
        exp = build_experiment(name, domain)
        assert isinstance(exp.edge_builder, EdgeBuilder)
        thresholds.append(exp.edge_builder._reinforce)  # noqa: SLF001
    assert thresholds == sorted(thresholds)


def test_reinforce_ablation_runs_offline() -> None:
    from semrag.eval.harness import run_many

    results = run_many(["reinforce_085", "reinforce_092", "reinforce_097"], "incidents", 6)
    assert [r.name for r in results] == ["reinforce_085", "reinforce_092", "reinforce_097"]
    for r in results:
        assert r.num_docs == 17
        assert r.redundancy is not None
        assert r.order_tau is not None
        assert 0.0 <= r.redundancy <= 1.0


def test_roles_ablation_group_runs_offline() -> None:
    from semrag.eval.harness import run_many

    results = run_many(
        ["role_aware", "role_single", "role_no_prefix", "role_conf_gate"],
        "recruiting",
        5,
    )
    assert len(results) == 4
    for r in results:
        assert 0.0 <= r.recall_at_k <= 1.0
        assert r.num_vectors > 0


def test_expanded_golden_buckets_still_valid() -> None:
    from semrag.eval.loader import load_corpus, load_golden

    golden = load_golden("recruiting")
    buckets = {q.bucket for q in golden}
    assert {"A0", "A1", "A2", "A3", "A4", "A5"} <= buckets
    # Expanded A3 / A2 / A5 coverage for thesis-quality strata.
    assert sum(1 for q in golden if q.bucket == "A3") >= 8
    assert sum(1 for q in golden if q.bucket == "A2") >= 8
    assert sum(1 for q in golden if q.bucket == "A5") >= 5

    docs = {d.doc_id: d.source_text for d in load_corpus("recruiting")}
    for q in golden:
        for span in q.relevant_texts:
            assert span.text in docs[span.doc_id], f"{q.query!r}: missing {span.text!r}"


def test_incidents_covers_dns_and_extra_point_queries() -> None:
    from semrag.eval.loader import load_corpus, load_golden

    golden = load_golden("incidents")
    queries = {q.query for q in golden}
    assert any("dns" in q.lower() for q in queries)
    doc_ids = {d.doc_id for d in load_corpus("incidents")}
    for q in golden:
        assert set(q.relevant_docs) <= doc_ids
