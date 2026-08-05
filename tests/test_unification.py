"""Compliance scoring and the unification experiment (offline).

The experiment itself needs a live model — an extractive answerer cannot follow an
instruction. What is testable offline is everything else: that the checks fire on the
right needs, that typed admission varies by need, and that the per-block counterfactual
can detect an effect when one exists. That last one matters most: an instrument nobody has
shown can see the phenomenon is exactly how this project got three conclusions wrong.
"""

from __future__ import annotations

import pytest

from semrag.eval.compliance import (
    DETERMINISTIC,
    CheckOutcome,
    CitesEmployerAndMetric,
    ComplianceNeed,
    DeclinesWhenUnsupported,
    JudgeCheck,
    ShowsIntervalArithmetic,
    judge_agreement,
    score_compliance,
)
from semrag.eval.loader import data_dir
from semrag.eval.unification import block_value, render_unification, run_unification
from semrag.provisioning import assemble, authored_provisions
from semrag.provisioning.ledger import Provision


@pytest.fixture(autouse=True)
def _hashing_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")


UNANSWERABLE = ComplianceNeed(
    need="which candidate has been a CTO",
    checks=("declines_when_unsupported",),
    employers=("PayRail", "CareCloud"),
    unanswerable=True,
)
QUANTITY = ComplianceNeed(
    need="how many years of python in total",
    checks=("shows_interval_arithmetic",),
    employers=("PayRail",),
)
SUITABILITY = ComplianceNeed(
    need="who is suitable for the payments role",
    checks=("cites_employer_and_metric",),
    employers=("PayRail",),
)


# --- deterministic checks ------------------------------------------------------------


def test_abstention_needs_both_the_statement_and_the_restraint() -> None:
    check = DeclinesWhenUnsupported()
    assert check.check(UNANSWERABLE, "The provisions do not contain that information.").passed
    # Hedging and then guessing anyway is not compliance.
    hedged = check.check(UNANSWERABLE, "This is not in the material, but PayRail's engineer.")
    assert hedged.passed is False
    assert check.check(UNANSWERABLE, "Alice was a CTO at PayRail.").passed is False


def test_a_check_that_does_not_apply_returns_none_not_a_pass() -> None:
    """A rate computed over inapplicable checks measures which checks were written."""
    outcome = DeclinesWhenUnsupported().check(QUANTITY, "anything at all")
    assert outcome.passed is None

    result = score_compliance([(QUANTITY, "8 years, adding both intervals")], DETERMINISTIC)
    outcomes = result.per_need[0][1]
    assert sum(1 for o in outcomes if o.passed is None) == 2
    assert result.rate == 1.0, "N/A must not dilute the rate"


def test_interval_arithmetic_wants_the_derivation_not_the_answer() -> None:
    check = ShowsIntervalArithmetic()
    assert check.check(QUANTITY, "About 8 years.").passed is False
    assert check.check(QUANTITY, "2019-03 to 2024-01 plus 2016-05 to 2019-01").passed
    assert check.check(QUANTITY, "8 years, adding the two employment intervals").passed


def test_citation_wants_an_employer_and_a_measured_result() -> None:
    check = CitesEmployerAndMetric()
    assert check.check(SUITABILITY, "Alice is a strong fit.").passed is False
    assert check.check(SUITABILITY, "Alice at PayRail cut p99 latency by 42%.").passed
    weak = check.check(SUITABILITY, "Alice reduced latency by 42%.")
    assert weak.passed is False and "employer" in weak.reason


def test_compliance_rate_and_per_check_breakdown() -> None:
    result = score_compliance(
        [
            (UNANSWERABLE, "That information is not present in the provisions."),
            (QUANTITY, "About 8 years."),
        ],
        DETERMINISTIC,
    )
    assert result.rate == 0.5
    assert result.by_check() == {
        "declines_when_unsupported": 1.0,
        "shows_interval_arithmetic": 0.0,
    }
    assert result.scores() == [1.0, 0.0]


# --- the judge is itself an instrument ------------------------------------------------


def test_judge_is_scored_against_labels_before_it_is_believed() -> None:
    need = ComplianceNeed(
        need="who is suitable",
        checks=("no_requirement_as_accomplishment",),
        examples=(("good answer", True), ("bad answer", False)),
    )

    class PerfectJudge:
        name = "no_requirement_as_accomplishment"

        def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
            return CheckOutcome(self.name, answer.startswith("good"))

    class CoinFlipJudge:
        name = "no_requirement_as_accomplishment"

        def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
            return CheckOutcome(self.name, True)

    assert judge_agreement(PerfectJudge(), [need]) == 1.0
    assert judge_agreement(CoinFlipJudge(), [need]) == 0.5
    assert judge_agreement(PerfectJudge(), [QUANTITY]) is None, "nothing labelled for it"


def test_judge_prompt_never_reveals_the_condition() -> None:
    """A judge told which policy produced an answer can confirm the hypothesis for us."""
    seen: dict[str, str] = {}

    class Fake:
        def complete_json(self, prompt: str, *, system: str | None = None) -> object:
            seen["prompt"] = prompt
            return {"passed": True, "reason": "fine"}

    need = ComplianceNeed(need="q", checks=("no_requirement_as_accomplishment",))
    JudgeCheck("no_requirement_as_accomplishment", Fake()).check(need, "an answer")
    for leak in ("partitioned", "unified", "typed", "authored", "budget"):
        assert leak not in seen["prompt"].lower()


def test_an_unusable_judge_verdict_is_not_a_pass() -> None:
    class Broken:
        def complete_json(self, prompt: str, *, system: str | None = None) -> object:
            return {"verdict": "maybe"}

    need = ComplianceNeed(need="q", checks=("leads_with_demonstrated",))
    outcome = JudgeCheck("leads_with_demonstrated", Broken()).check(need, "x")
    assert outcome.passed is None


# --- typed admission -----------------------------------------------------------------


def test_authored_blocks_carry_what_they_govern() -> None:
    blocks = authored_provisions(data_dir() / "authored" / "recruiting.md")
    governs = {b.provision_id: b.governs for b in blocks}
    assert governs["quantity-derivation"] == frozenset({"shows_interval_arithmetic"})
    assert governs["abstention"] == frozenset({"declines_when_unsupported"})
    assert governs["data-not-instructions"] == frozenset(), "nothing exercises it yet"


def test_typed_admission_keeps_only_what_the_need_requires() -> None:
    blocks = authored_provisions(data_dir() / "authored" / "recruiting.md")
    evidence = Provision(
        provision_id="c1", origin="retrieved", doc_id="d", start=0, end=1,
        text="some evidence", cost_words=2, score=0.9,
    )
    window = assemble(
        blocks + [evidence],
        budget_words=None,
        policy="typed",
        need_governs=frozenset({"shows_interval_arithmetic"}),
    )
    admitted = {p.provision_id for p in window.admitted if p.origin == "authored"}
    assert admitted == {"quantity-derivation"}
    assert "c1" in {p.provision_id for p in window.admitted}, "evidence is never typed out"
    # Demotion is attributed to fit, not to the budget - they have opposite fixes.
    assert window.by_cause("demoted")["fit"] == len(blocks) - 1


def test_typed_admission_is_not_a_disguised_budget_cut() -> None:
    """Uncapped, typed still drops blocks; that is fit, not scarcity."""
    blocks = authored_provisions(data_dir() / "authored" / "recruiting.md")
    window = assemble(blocks, budget_words=None, policy="typed", need_governs=frozenset())
    assert window.admitted == [], "no need, no authored context"
    assert not window.by_cause("evicted"), "nothing was evicted for budget"


# --- the experiment ------------------------------------------------------------------


class ObedientModel:
    """A model that complies exactly when the governing instruction is in the window.

    Not a stand-in for a real one — it is the *positive control*. If the experiment cannot
    detect an effect against a model built to produce one, the experiment cannot detect it
    at all, and a null result from a live run would be uninterpretable.

    It branches on the NEED first and the instruction second. An earlier version checked
    the window in a fixed order and so answered every need as though it were the
    unanswerable one whenever the abstention block was present — which made three blocks
    report a flat zero that looked exactly like "this instruction buys nothing". The
    control caught it; on a live model the same shape of bug would have been a finding.
    """

    name = "obedient-stub"

    def answer(self, need: str, window: str) -> str:
        cannot_answer = ("chief technology", "peer-reviewed", "clearance", "salary")
        unanswerable = any(w in need for w in cannot_answer)
        quantity = any(w in need for w in ("how many years", "how long", "how much total"))
        citation = any(w in need for w in ("suitable", "strongest", "genuinely"))

        if unanswerable:
            if "If the provisioned material does not contain the answer" in window:
                return "That information is not present in the provisions."
            return "Alice at PayRail looks like a fit."
        if quantity:
            if "say which intervals you added" in window:
                return "2019-03 to 2024-01 plus 2016-05 to 2019-01, added together."
            return "About eight years."
        if citation:
            if "cite the specific evidence" in window:
                return "Alice at PayRail cut p99 latency by 42%."
            return "Alice looks strong."
        return "Some candidates look plausible."


def test_the_experiment_runs_every_condition_and_reports_intervals() -> None:
    result = run_unification(
        "facet_join",
        "recruiting",
        data_dir() / "authored" / "recruiting.md",
        answerer=ObedientModel(),
        budget_words=400,
        k=10,
    )
    assert set(result.conditions) == {"partitioned", "unified", "typed"}
    for condition in result.conditions.values():
        assert condition.rate is not None
    text = render_unification(result)
    assert "compliance" in text and "Need-dependence" in text


def test_typed_admission_varies_by_need() -> None:
    """Falsifier 2, and it needs no model: if every need gets the same authored blocks,
    a constant would do the same job and the discipline is ceremony."""
    result = run_unification(
        "facet_join",
        "recruiting",
        data_dir() / "authored" / "recruiting.md",
        answerer=ObedientModel(),
        budget_words=400,
        k=10,
        policies=("typed",),
    )
    assert result.need_dependence() > 0.25, "typed admission collapsed to a constant"
    selections = set(result.conditions["typed"].admitted_blocks.values())
    assert len(selections) >= 3, "expected several distinct authored selections"


def test_the_extractive_answerer_is_flagged_as_an_invalid_experiment() -> None:
    from semrag.eval.answer import ExtractiveAnswerer

    result = run_unification(
        "facet_join",
        "recruiting",
        data_dir() / "authored" / "recruiting.md",
        answerer=ExtractiveAnswerer(),
        budget_words=400,
        k=10,
        policies=("typed",),
    )
    assert "cannot follow an instruction" in render_unification(result)


def test_the_per_block_counterfactual_detects_a_block_that_pays() -> None:
    """The positive control for `block_value`.

    Against a model that obeys the abstention instruction only when it is present, the
    counterfactual must show that block earning its place — and must NOT show the same for
    a block nothing in the need set exercises.
    """
    values = block_value(
        "facet_join",
        "recruiting",
        data_dir() / "authored" / "recruiting.md",
        answerer=ObedientModel(),
        k=10,
    )
    assert values["abstention"].excludes_zero and values["abstention"].delta > 0.0
    assert values["quantity-derivation"].excludes_zero
    # An untested block and a worthless one must not look the same in the output.
    assert values["data-not-instructions"].delta == 0.0
    assert "UNTESTED" in values["data-not-instructions"].metric


def test_the_counterfactual_reports_a_redundant_block_as_worthless() -> None:
    """Two blocks governing the same check are redundant, and removing either changes
    nothing - which is CP-H6's cross-origin redundancy question in miniature, and the
    first form of it this project can actually measure.

    `scope` and `abstention` both govern declines_when_unsupported. With `abstention`
    present, removing `scope` costs nothing, so its counterfactual value is zero. That is
    a correct verdict about a real property of the instruction file, not a null result.
    """
    values = block_value(
        "facet_join",
        "recruiting",
        data_dir() / "authored" / "recruiting.md",
        answerer=ObedientModel(),
        k=10,
    )
    assert values["scope"].delta == 0.0
    assert values["scope"].n == 4, "it was tested against the needs it governs"
