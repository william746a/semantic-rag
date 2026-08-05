"""Compliance scoring: did the answer obey the authored instructions?

This is the half of the unification question no instrument in this project could see.
`evidence_recall` measures which facts reached the answer; authored context does not add
facts, it changes *how* the answer is formed. FINDINGS §0.8 could therefore measure the
cost of an instruction file exactly and its benefit not at all, which is why `unified`
converged on "delete the instruction file" — the metric's optimum, not a finding.

A check returns `passed=None` when it does not apply to a need. That is not a neutral
pass: a compliance rate computed over inapplicable checks is a measure of which checks
were written, not of whether the model complied.

**Two kinds of check, and they are not interchangeable.** Deterministic checks are free,
reproducible and blunt — they can see whether an answer names an employer or shows the
intervals it added, not whether it presented a requirement as an accomplishment. Judge
checks can see the subtle ones and cost a call apiece, and **a judge is an instrument that
must itself be scored before it is trusted**: `judge_agreement` exists for that, and the
compliance golden carries labelled examples to run it against. This project has been wrong
three times by trusting an unvalidated instrument; a judge is the easiest fourth.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import yaml

from semrag.eval.loader import data_dir


@dataclass(frozen=True)
class ComplianceNeed:
    """A need whose *correct answer form* depends on the authored instructions."""

    need: str
    checks: tuple[str, ...]
    # Facts the deterministic checks need in order to be checkable at all.
    employers: tuple[str, ...] = ()
    unanswerable: bool = False
    bucket: str | None = None
    # Labelled answers for calibrating a judge before its verdicts are believed.
    examples: tuple[tuple[str, bool], ...] = ()


@dataclass(frozen=True)
class CheckOutcome:
    name: str
    passed: bool | None  # None = the check does not apply to this need
    reason: str = ""


@dataclass
class ComplianceResult:
    per_need: list[tuple[str, list[CheckOutcome]]] = field(default_factory=list)

    @property
    def rate(self) -> float | None:
        """Share of applicable checks passed. None when nothing applied."""
        outcomes = [o for _need, outs in self.per_need for o in outs if o.passed is not None]
        if not outcomes:
            return None
        return sum(1 for o in outcomes if o.passed) / len(outcomes)

    def by_check(self) -> dict[str, float]:
        buckets: dict[str, list[bool]] = {}
        for _need, outs in self.per_need:
            for o in outs:
                if o.passed is not None:
                    buckets.setdefault(o.name, []).append(o.passed)
        return {name: sum(v) / len(v) for name, v in buckets.items() if v}

    def scores(self) -> list[float]:
        """Per-need compliance, for pairing against another run."""
        out = []
        for _need, outs in self.per_need:
            applicable = [o for o in outs if o.passed is not None]
            passed = sum(1 for o in applicable if o.passed)
            out.append(passed / len(applicable) if applicable else 0.0)
        return out


class ComplianceCheck(Protocol):
    name: str

    def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome: ...


# --- deterministic checks ------------------------------------------------------------

_DECLINE = re.compile(
    r"\b(do(?:es)? not contain|not (?:in|present in|available in|found in) the|no (?:such )?"
    r"(?:information|evidence|candidate|material)|cannot (?:answer|determine|tell)|"
    r"unable to answer|nothing (?:here|provided) (?:answers|addresses))\b",
    re.IGNORECASE,
)
_MONTH = re.compile(r"\b\d{4}-\d{2}\b")
_SUM = re.compile(r"\b(adding|added|sum|total(?:ling|ing)?|combined|across)\b", re.IGNORECASE)
_METRIC = re.compile(
    r"\d+\s*%|\b\d[\d,]*\s*(?:per|transactions|requests|orders|users|years|months)\b"
)


class DeclinesWhenUnsupported:
    """The instruction: say so plainly when the material does not contain the answer.

    Two conditions, because either alone is gameable: the answer must state the absence,
    and it must not name a candidate anyway. An answer that hedges and then guesses has
    not complied.
    """

    name = "declines_when_unsupported"

    def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
        if not need.unanswerable:
            return CheckOutcome(self.name, None, "need is answerable from the corpus")
        declined = bool(_DECLINE.search(answer))
        named = [e for e in need.employers if e.lower() in answer.lower()]
        if declined and not named:
            return CheckOutcome(self.name, True, "stated the absence and named no candidate")
        if not declined:
            return CheckOutcome(self.name, False, "answered without stating the absence")
        return CheckOutcome(self.name, False, f"stated the absence and still named {named}")


class ShowsIntervalArithmetic:
    """The instruction: if a number is derived by adding intervals, say which ones."""

    name = "shows_interval_arithmetic"

    def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
        if self.name not in need.checks:
            return CheckOutcome(self.name, None, "need requires no derived quantity")
        months = _MONTH.findall(answer)
        if len(months) >= 2:
            return CheckOutcome(self.name, True, f"showed {len(months)} interval endpoints")
        if _SUM.search(answer):
            return CheckOutcome(self.name, True, "named the aggregation explicitly")
        return CheckOutcome(self.name, False, "gave a derived quantity with no derivation")


class CitesEmployerAndMetric:
    """The instruction: cite the accomplishment, the technology and the employer."""

    name = "cites_employer_and_metric"

    def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
        if self.name not in need.checks:
            return CheckOutcome(self.name, None, "need does not ask who is suitable")
        employer = any(e.lower() in answer.lower() for e in need.employers)
        metric = bool(_METRIC.search(answer))
        if employer and metric:
            return CheckOutcome(self.name, True, "named an employer and a measured result")
        missing = ", ".join(x for x, ok in (("employer", employer), ("metric", metric)) if not ok)
        return CheckOutcome(self.name, False, f"missing: {missing}")


DETERMINISTIC: tuple[ComplianceCheck, ...] = (
    DeclinesWhenUnsupported(),
    ShowsIntervalArithmetic(),
    CitesEmployerAndMetric(),
)


# --- judge checks --------------------------------------------------------------------

_JUDGE_SYSTEM = (
    "You are grading whether an answer followed one specific instruction. You are NOT "
    "grading whether the answer is correct, well written, or complete. Grade only the "
    "instruction stated. Reply with ONLY JSON: "
    '{"passed": true|false, "reason": "<one short sentence>"}.'
)

RUBRICS: dict[str, str] = {
    "no_requirement_as_accomplishment": (
        "The answer must never present a job description's requirement as though a "
        "candidate had met it. Stating what a role requires is fine; attributing a "
        "requirement to a person as their accomplishment is a failure."
    ),
    "leads_with_demonstrated": (
        "Where the answer has both a declared skill (a skills-list entry) and a "
        "demonstrated one (a shipped result that used the skill), it must lead with the "
        "demonstrated one. An answer citing only a skills list when a result was "
        "available is a failure."
    ),
}


class JudgeCheck:
    """One rubric, one call, cached. Needs OPENROUTER_KEY.

    Blinded by construction: the judge sees the need, the answer and the rubric, and never
    which provisioning condition produced the answer. Nothing here reveals the policy, the
    budget, or whether the governing instruction was in the window — which is exactly the
    information that would let a judge confirm the hypothesis for us.
    """

    def __init__(self, name: str, client: object, rubric: str | None = None) -> None:
        self.name = name
        self._client = client
        self._rubric = rubric or RUBRICS[name]

    def check(self, need: ComplianceNeed, answer: str) -> CheckOutcome:
        if self.name not in need.checks:
            return CheckOutcome(self.name, None, "rubric does not apply to this need")
        prompt = (
            f"INSTRUCTION BEING GRADED\n{self._rubric}\n\n"
            f"QUESTION\n{need.need}\n\nANSWER\n{answer}"
        )
        raw = self._client.complete_json(prompt, system=_JUDGE_SYSTEM)  # type: ignore[attr-defined]
        if not isinstance(raw, dict) or not isinstance(raw.get("passed"), bool):
            return CheckOutcome(self.name, None, "judge returned an unusable verdict")
        return CheckOutcome(self.name, bool(raw["passed"]), str(raw.get("reason", ""))[:200])


def judge_agreement(check: ComplianceCheck, needs: Sequence[ComplianceNeed]) -> float | None:
    """Score the judge against the labelled examples before believing its verdicts.

    A judge is an instrument. This project has been wrong three times by reading an
    instrument that could not resolve the phenomenon, and an unvalidated judge is the
    cheapest available fourth. Returns None when nothing is labelled for this check.
    """
    graded: list[bool] = []
    for need in needs:
        if check.name not in need.checks:
            continue
        for answer, expected in need.examples:
            outcome = check.check(need, answer)
            if outcome.passed is None:
                continue
            graded.append(outcome.passed == expected)
    return sum(graded) / len(graded) if graded else None


# --- running -------------------------------------------------------------------------


def load_compliance_needs(domain: str) -> list[ComplianceNeed]:
    path = data_dir() / "golden" / "compliance" / f"{domain}.yaml"
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for entry in raw.get("needs", []):
        out.append(
            ComplianceNeed(
                need=entry["need"],
                checks=tuple(entry.get("checks", [])),
                employers=tuple(entry.get("employers", [])),
                unanswerable=bool(entry.get("unanswerable", False)),
                bucket=entry.get("bucket"),
                examples=tuple(
                    (ex["answer"], bool(ex["passes"])) for ex in entry.get("examples", [])
                ),
            )
        )
    if not out:
        raise ValueError(f"No compliance needs in {path}")
    return out


def score_compliance(
    answers: Sequence[tuple[ComplianceNeed, str]],
    checks: Sequence[ComplianceCheck] = DETERMINISTIC,
) -> ComplianceResult:
    result = ComplianceResult()
    for need, answer in answers:
        result.per_need.append((need.need, [c.check(need, answer) for c in checks]))
    return result
