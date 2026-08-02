"""Ablation wiring tests (offline, hashing embedder)."""

from __future__ import annotations

import pytest

from semrag.domains import get_domain
from semrag.domains.vocab import VocabTerm, Vocabulary
from semrag.experiments import build_experiment
from semrag.experiments.ablations import GROUPS, register_ablations
from semrag.interfaces import QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.query.join import GatePreferenceJoin
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stores.sqlite_graph import SQLiteGraphStore

register_ablations()


def test_all_ablation_experiments_buildable(monkeypatch: pytest.MonkeyPatch) -> None:
    # The `classifier` group is LLM-backed; stub the client so wiring is still checked
    # in a container with no OPENROUTER_KEY. Only construction is exercised here - no
    # call is made, so the stub never has to answer anything.
    monkeypatch.setattr("semrag.experiments.registry.build_llm_client", lambda *a, **k: object())
    for _group, (domain_name, names) in GROUPS.items():
        domain = get_domain(domain_name)
        for name in names:
            assert build_experiment(name, domain).name == name


def test_single_role_chunker_forces_one_role() -> None:
    doc = MarkdownParser().parse(
        "d", "# T\n\n- reduced latency 40% and proficient in python\n", "recruiting"
    )
    from semrag.stages.annotator_heuristic import HeuristicAnnotator

    spans = HeuristicAnnotator(get_domain("recruiting")).annotate(doc)
    multi = RoleAwareChunker().chunk(doc, spans)
    single = RoleAwareChunker(single_role=True).chunk(doc, spans)
    assert all(len(c.rhetorical_roles) <= 1 for c in single)
    assert len(single) == len(multi)


def test_hard_join_mode_actually_drops_with_audit() -> None:
    """The rejected uniform-hard design, kept as an ablation: unknown docs ARE
    dropped (unlike hybrid) and every drop is audited."""
    vocab = Vocabulary("recruiting", (VocabTerm("python", "TechStack"),))
    graph = SQLiteGraphStore()  # empty: nothing is known-present
    join = GatePreferenceJoin(graph, vocab, mode="hard")
    intent = QueryIntent(
        raw="python",
        constraints=(QueryConstraint(raw="python", dimension="TechStack", value="python"),),
    )
    hits = [SearchHit(chunk_id="c1", doc_id="d1", role="_plain", score=0.9)]
    result = join.join(intent, hits, k=5)
    assert result.hits == []  # hard mode drops unknowns - the measured FN cost
    assert result.audit and all(a.get("reason") for a in result.audit)


def test_join_mode_validation() -> None:
    vocab = Vocabulary("recruiting", ())
    with pytest.raises(ValueError, match="Unknown join mode"):
        GatePreferenceJoin(SQLiteGraphStore(), vocab, mode="nope")


def test_ablate_group_runs_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")
    from semrag.eval.harness import run_many

    results = run_many(["join_hybrid", "join_hard", "join_soft"], "recruiting", 5)
    assert [r.name for r in results] == ["join_hybrid", "join_hard", "join_soft"]
    hybrid, hard, _soft = results
    # The asymmetry the join exists to avoid: hard filtering must never do better
    # on false negatives than hybrid.
    assert hard.relevant_drops >= hybrid.relevant_drops
