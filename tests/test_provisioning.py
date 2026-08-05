"""The provision ledger: origins, causes, and the two budget policies.

PREAMBLE §3 and §6.1. These are the guardrails for the claim CONTRIBUTIONS §3.4 calls
"asserted rather than demonstrated" — that authored and retrieved context can live under
one budget, one taxonomy and one audit trail.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from semrag.eval.loader import data_dir
from semrag.provisioning import Provision, assemble, authored_provisions, retrieved_provisions


def _p(pid: str, origin: str, words: int, score: float, cause: str = "score") -> Provision:
    return Provision(
        provision_id=pid,
        origin=origin,  # type: ignore[arg-type]
        doc_id="d",
        start=0,
        end=words,
        text=" ".join(["w"] * words),
        cost_words=words,
        score=score,
        supply_cause=cause,
    )


# --- the record ---------------------------------------------------------------------


def test_authored_context_is_addressed_not_copied() -> None:
    """DECISIONS 0001/0002 across origins. A unified discipline that needed a second
    representation for authored text would have failed before the first measurement."""
    path = data_dir() / "authored" / "recruiting.md"
    source = path.read_text(encoding="utf-8")
    provisions = authored_provisions(path)

    assert provisions, "no authored provisions parsed"
    for p in provisions:
        assert source[p.start : p.end] == p.text, "offsets must resolve to the text"
        assert p.origin == "authored"
        assert p.authority in ("governing", "advisory", "referential", "inert")
        assert p.stability == "invariant"
    # The sidecar decides authority per block, and it is not uniform: most of the file is
    # governing, one block is merely advisory. A file where every block had the same
    # authority would not be exercising the field at all.
    authorities = {p.authority for p in provisions}
    assert "governing" in authorities and len(authorities) > 1


def test_authored_provisions_sort_below_retrieved_by_default() -> None:
    """The default priority makes authored context evicted FIRST under a unified budget,
    which is the setting most favourable to unification - deliberately, so the measured
    value of unification is an upper bound rather than a tuned result."""
    authored = authored_provisions(data_dir() / "authored" / "recruiting.md")
    assert all(p.score == 0.0 for p in authored)
    assert all(p.score < 0.01 for p in authored)


# --- assembly and the two policies ---------------------------------------------------


def test_every_provision_gets_a_ledger_entry() -> None:
    """Nothing may vanish silently: an unattributable decision is the bug §6.1 names."""
    supplied = [_p("a", "authored", 50, 0.0), _p("r1", "retrieved", 30, 0.9)]
    window = assemble(supplied, budget_words=10)
    assert len(window.entries) == len(supplied)
    assert {e.provision.provision_id for e in window.entries} == {"a", "r1"}
    assert all(e.cause and e.reason for e in window.entries)


def test_partitioned_reserves_authored_even_when_it_alone_blows_the_budget() -> None:
    """The honest model of a fixed prompt: it is not negotiable, so it is not evictable."""
    supplied = [_p("a", "authored", 200, 0.0), _p("r1", "retrieved", 20, 0.9)]
    window = assemble(supplied, budget_words=100, policy="partitioned")
    admitted = {p.provision_id for p in window.admitted}
    assert "a" in admitted, "reserved context must survive its own budget"
    assert "r1" not in admitted, "and it must crowd out the evidence"
    assert window.by_cause("evicted") == {"budget": 1}


def test_unified_evicts_authored_to_make_room_for_evidence() -> None:
    """The operational content of the unification premise, in one assertion."""
    supplied = [_p("a", "authored", 200, 0.0), _p("r1", "retrieved", 20, 0.9)]
    window = assemble(supplied, budget_words=100, policy="unified")
    admitted = {p.provision_id for p in window.admitted}
    assert admitted == {"r1"}, "a low-priority authored block must lose to evidence"


def test_eviction_order_is_not_layout_order() -> None:
    """CP-H5 measured layout as worth a great deal on its own, so a difference between
    the two policies must not be able to smuggle in a reordering effect."""
    supplied = [
        _p("a", "authored", 10, 0.0),
        _p("r1", "retrieved", 10, 0.5),
        _p("r2", "retrieved", 10, 0.9),
    ]
    window = assemble(supplied, budget_words=100, policy="unified")
    # r2 outranks r1 for eviction purposes, but the window keeps the supplied order.
    assert [p.provision_id for p in window.admitted] == ["a", "r1", "r2"]
    assert "[1] (authored/untagged)" in window.render()


def test_budget_spend_is_reported_per_origin() -> None:
    """The number a partitioned system structurally cannot produce."""
    supplied = [_p("a", "authored", 40, 0.0), _p("r1", "retrieved", 30, 0.9)]
    window = assemble(supplied, budget_words=100, policy="partitioned")
    assert window.words_by_origin() == {"authored": 40, "retrieved": 30}
    assert window.words == 70


def test_uncapped_admits_everything() -> None:
    supplied = [_p("a", "authored", 40, 0.0), _p("r1", "retrieved", 30, 0.9)]
    for policy in ("unified", "partitioned"):
        window = assemble(supplied, budget_words=None, policy=policy)  # type: ignore[arg-type]
        assert len(window.admitted) == 2, policy


# --- cause attribution ---------------------------------------------------------------


@pytest.fixture(scope="module")
def stack() -> tuple[object, object]:
    import os

    os.environ["SEMRAG_EMBEDDING_BACKEND"] = "hashing"
    from semrag.domains import get_domain
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.experiments import build_experiment
    from semrag.settings import load_settings

    domain = get_domain("recruiting")
    model = build_embedding_model(load_settings())
    experiment = build_experiment("facet_join", domain)
    store, artifacts = build_index(experiment, "recruiting", model)
    return experiment.build_retriever(model, store, domain, artifacts), artifacts


def test_recalled_provisions_are_derived_not_retrieved(stack: tuple) -> None:
    """The bundle store is a supplier, not a search result.

    Every provision in every CP measurement to date was stamped `retrieved`, which is why
    the unification premise had nothing to compare. This is the first origin in the system
    that similarity did not produce.

    k=4 deliberately. Recall *fires* at k=2 as well, but every recalled hit is then cut by
    the top-k, so it reaches the audit and never reaches the window — see
    `test_recall_must_reach_the_window_not_only_the_audit` in test_facets.py. Asserting on
    the audit alone would have made this test pass on a recall path that delivers nothing.
    """
    retriever, artifacts = stack
    out = retriever.retrieve("candidates with 5 or more years of python", 4)
    provisions = retrieved_provisions(out, artifacts)
    recalled = [p for p in provisions if p.supply_cause == "recall"]
    assert recalled, "expected the bundle store to supply a provision that reached the window"
    for p in recalled:
        assert p.origin == "derived"
        assert "similarity" in p.supply_reason


def test_causes_name_the_policy_responsible(stack: tuple) -> None:
    """`cause="score"` for everything defeats the ledger's whole purpose."""
    retriever, artifacts = stack
    out = retriever.retrieve("candidates with 5 or more years of python", 10)
    causes = {p.supply_cause for p in retrieved_provisions(out, artifacts)}
    assert causes <= {"recall", "composition", "fit", "score"}
    assert causes - {"score"}, "no provision was attributed to any policy but similarity"


def test_role_matched_provisions_are_attributed_to_fit(stack: tuple) -> None:
    retriever, artifacts = stack
    out = retriever.retrieve("what are the requirements for the data engineer role", 10)
    provisions = retrieved_provisions(out, artifacts, need_roles=("Requirement",))
    fit = [p for p in provisions if p.supply_cause == "fit"]
    assert fit, "a role-targeted need must attribute at least one admission to fit"
    assert all("Requirement" in p.role or p.role for p in fit)


def test_provisions_carry_a_resolvable_address(stack: tuple) -> None:
    retriever, artifacts = stack
    out = retriever.retrieve("python engineer", 5)
    for p in retrieved_provisions(out, artifacts):
        source = artifacts.docs[p.doc_id].source_text
        assert source[p.start : p.end] == p.text


def test_authored_file_exists_for_the_recruiting_domain() -> None:
    assert Path(data_dir() / "authored" / "recruiting.md").is_file()
