"""The unification experiment: should ONE admission discipline govern both origins?

FINDINGS §0.8 measured the cost of authored context and could not measure its benefit, so
it could only bound the answer. This runs both halves.

**The claim, stated so it can fail.** "One admission discipline should govern authored and
retrieved context alike" is not "put them in one budget" — that is arithmetic, and
§0.8 already priced it. It is that the *right amount and choice* of authored context
**varies by need**, so it must be decided per need by a policy rather than once by a
constant. Three conditions make that testable:

| Condition | What it is | What it can express |
|---|---|---|
| `partitioned` | authored block reserved, inviolable | one fixed split, chosen once |
| `unified` | one budget, score-ordered, authored evictable | one fixed priority, chosen once |
| `typed` | authored admitted by fit to *this* need | a different split per need |

`typed` is the hypothesis. It wins only if instructions that matter for a need are present
and instructions that do not are absent — which no constant can do.

**Two falsifiers, and either one sinks it:**

1. **No compliance effect.** If admitting the governing instruction does not raise
   compliance, authored context buys nothing here and there is nothing to unify. The
   per-block counterfactual (`block_value`) measures this directly and answers
   CONTRIBUTIONS §3.4's *"what does this instruction file actually buy?"*.
2. **Need-independence.** If the best authored selection is the same for every need,
   a constant suffices and a discipline is ceremony. `need_dependence` measures it.

Both are computable from one run. Neither is decidable on the extractive answerer, which
cannot follow an instruction — this file exists to be run live, and `--llm` is the switch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import structlog

from semrag.eval.answer import Answerer
from semrag.eval.compliance import (
    DETERMINISTIC,
    ComplianceCheck,
    ComplianceNeed,
    ComplianceResult,
    load_compliance_needs,
    score_compliance,
)
from semrag.eval.stats import PairedDelta, paired_bootstrap
from semrag.provisioning import Provision, assemble, authored_provisions, retrieved_provisions
from semrag.provisioning.ledger import BudgetPolicy

log = structlog.get_logger(__name__)


class _Retriever(Protocol):
    def retrieve(self, query: str, k: int) -> object: ...


@dataclass
class ConditionResult:
    policy: str
    compliance: ComplianceResult
    mean_authored_words: float = 0.0
    mean_window_words: float = 0.0
    # need -> the authored block ids that reached the window. The evidence for or against
    # need-dependence, and the thing a constant policy cannot vary.
    admitted_blocks: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def rate(self) -> float | None:
        return self.compliance.rate


@dataclass
class UnificationResult:
    experiment: str
    domain: str
    answerer: str
    budget_words: int | None
    k: int
    conditions: dict[str, ConditionResult] = field(default_factory=dict)
    # block id -> compliance with it admitted minus compliance with it evicted.
    block_value: dict[str, PairedDelta] = field(default_factory=dict)

    def delta(self, a: str, b: str) -> PairedDelta:
        """Paired interval on compliance, condition `b` minus condition `a`."""
        return paired_bootstrap(
            self.conditions[a].compliance.scores(),
            self.conditions[b].compliance.scores(),
            metric=f"compliance({b} - {a})",
        )

    def need_dependence(self) -> float:
        """Share of needs whose typed admission differs from the most common selection.

        0.0 means every need got the same authored blocks, so a constant would have done
        the same job and the discipline earned nothing. This is falsifier 2, as a number.
        """
        typed = self.conditions.get("typed")
        if typed is None or not typed.admitted_blocks:
            return 0.0
        selections = list(typed.admitted_blocks.values())
        modal = max(set(selections), key=selections.count)
        return sum(1 for s in selections if s != modal) / len(selections)


def _window_for(
    need: ComplianceNeed,
    retriever: _Retriever,
    artifacts: object,
    authored: list[Provision],
    *,
    k: int,
    budget_words: int | None,
    policy: BudgetPolicy,
) -> tuple[str, list[Provision], int]:
    out = retriever.retrieve(need.need, k)
    supplied = authored + retrieved_provisions(out, artifacts)  # type: ignore[arg-type]
    window = assemble(
        supplied,
        budget_words=budget_words,
        policy=policy,
        need_governs=frozenset(need.checks),
    )
    return window.render(), window.admitted, window.words


def run_unification(
    experiment_name: str,
    domain_name: str,
    authored_path: str | Path,
    *,
    answerer: Answerer,
    budget_words: int | None = 400,
    k: int = 25,
    checks: tuple[ComplianceCheck, ...] = DETERMINISTIC,
    policies: tuple[BudgetPolicy, ...] = ("partitioned", "unified", "typed"),
    needs: list[ComplianceNeed] | None = None,
) -> UnificationResult:
    """Run every condition over the compliance needs and score the answers.

    `answerer` is required and has no default on purpose. The extractive answerer returns
    the window verbatim, which cannot follow an instruction, so every compliance number it
    produces is an artifact of the window's wording. Passing it here is a valid smoke test
    and an invalid experiment, and the caller should have to say which they meant.
    """
    from semrag.domains import get_domain
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.experiments import build_experiment
    from semrag.settings import load_settings

    domain = get_domain(domain_name)
    model = build_embedding_model(load_settings())
    experiment = build_experiment(experiment_name, domain)
    store, artifacts = build_index(experiment, domain_name, model)
    retriever = experiment.build_retriever(model, store, domain, artifacts)
    authored = authored_provisions(authored_path)
    needs = needs or load_compliance_needs(domain_name)

    result = UnificationResult(
        experiment=experiment_name,
        domain=domain_name,
        answerer=answerer.name,
        budget_words=budget_words,
        k=k,
    )
    for policy in policies:
        answers: list[tuple[ComplianceNeed, str]] = []
        blocks: dict[str, tuple[str, ...]] = {}
        authored_words: list[int] = []
        window_words: list[int] = []
        for need in needs:
            window, admitted, words = _window_for(
                need,
                retriever,
                artifacts,
                authored,
                k=k,
                budget_words=budget_words,
                policy=policy,
            )
            answers.append((need, answerer.answer(need.need, window)))
            blocks[need.need] = tuple(
                p.provision_id for p in admitted if p.origin == "authored"
            )
            authored_words.append(sum(p.cost_words for p in admitted if p.origin == "authored"))
            window_words.append(words)
        result.conditions[policy] = ConditionResult(
            policy=policy,
            compliance=score_compliance(answers, checks),
            mean_authored_words=sum(authored_words) / len(authored_words),
            mean_window_words=sum(window_words) / len(window_words),
            admitted_blocks=blocks,
        )
        log.info(
            "unification_condition_done",
            policy=policy,
            compliance=result.conditions[policy].rate,
            authored_words=round(result.conditions[policy].mean_authored_words, 1),
        )
    return result


def block_value(
    experiment_name: str,
    domain_name: str,
    authored_path: str | Path,
    *,
    answerer: Answerer,
    budget_words: int | None = None,
    k: int = 25,
    checks: tuple[ComplianceCheck, ...] = DETERMINISTIC,
    scope: Literal["governed", "all"] = "governed",
    needs: list[ComplianceNeed] | None = None,
) -> dict[str, PairedDelta]:
    """Per-block counterfactual: what does each instruction actually buy?

    For every authored block, answer each need twice — once with the block in the window,
    once with it removed and everything else identical — and pair the compliance scores.
    This is PREAMBLE §6's counterfactual replay applied to authored context, and it is the
    number CONTRIBUTIONS §3.4 says nobody can produce today.

    `scope="governed"` scores each block against the needs it claims to govern, which is
    the diagnostic question: *for needs that require abstention, does the abstention block
    help?* `scope="all"` scores it against every need, which answers a different and more
    diluted question — what the block does to the average across all traffic — and needs
    several times the sample to resolve the same effect. A block governing nothing is
    scored against nothing and reports a flat zero either way, which is correct: it has no
    claim to test.

    Run uncapped by default. With a binding budget, removing a block frees room for another
    provision, so the comparison would confound "this instruction was worthless" with
    "something else was worth more" — two findings with opposite consequences.
    """
    from semrag.domains import get_domain
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.experiments import build_experiment
    from semrag.settings import load_settings

    domain = get_domain(domain_name)
    model = build_embedding_model(load_settings())
    experiment = build_experiment(experiment_name, domain)
    store, artifacts = build_index(experiment, domain_name, model)
    retriever = experiment.build_retriever(model, store, domain, artifacts)
    authored = authored_provisions(authored_path)
    all_needs = needs or load_compliance_needs(domain_name)

    def run(blocks: list[Provision], subset: list[ComplianceNeed]) -> list[float]:
        answers = []
        for need in subset:
            window, _admitted, _w = _window_for(
                need, retriever, artifacts, blocks, k=k, budget_words=budget_words, policy="unified"
            )
            answers.append((need, answerer.answer(need.need, window)))
        return score_compliance(answers, checks).scores()

    out: dict[str, PairedDelta] = {}
    for block in authored:
        if scope == "governed":
            subset = [n for n in all_needs if block.governs & set(n.checks)]
        else:
            subset = list(all_needs)
        if not subset:
            # No need exercises this block, so there is nothing to measure. Reported as a
            # flat zero over one observation rather than omitted: "we did not test it" and
            # "we tested it and it bought nothing" must not look the same in the output.
            out[block.provision_id] = paired_bootstrap(
                [0.0], [0.0], metric=f"compliance(+{block.provision_id}) UNTESTED"
            )
            continue
        with_block = run(authored, subset)
        without = run([p for p in authored if p.provision_id != block.provision_id], subset)
        out[block.provision_id] = paired_bootstrap(
            without, with_block, metric=f"compliance(+{block.provision_id})"
        )
    return out


def render_unification(result: UnificationResult) -> str:
    n = max((len(c.admitted_blocks) for c in result.conditions.values()), default=0)
    lines = [
        f"Unification experiment: {result.experiment} on {result.domain}  "
        f"|  answerer={result.answerer}  |  k={result.k}  |  budget={result.budget_words}w  "
        f"|  n={n} needs",
    ]
    if result.answerer == "extractive":
        lines.append(
            "!! answerer=extractive cannot follow an instruction. These compliance numbers "
            "are artifacts of the window's wording, not a result. Re-run with --llm."
        )
    lines += [
        "",
        f"{'condition':>13}  {'compliance':>11}  {'authored_w':>11}  {'window_w':>9}",
        "-" * 50,
    ]
    for policy, condition in result.conditions.items():
        rate = "-" if condition.rate is None else f"{condition.rate:.3f}"
        lines.append(
            f"{policy:>13}  {rate:>11}  {condition.mean_authored_words:>11.1f}  "
            f"{condition.mean_window_words:>9.1f}"
        )

    if {"partitioned", "typed"} <= result.conditions.keys():
        lines.append("")
        lines.append("Paired bootstrap on compliance, 95% interval:")
        for a, b in (("partitioned", "typed"), ("unified", "typed"), ("partitioned", "unified")):
            if {a, b} <= result.conditions.keys():
                d = result.delta(a, b)
                mark = "" if d.excludes_zero else "  (spans 0)"
                lines.append(f"  {b} - {a}: {d.delta:+.3f} [{d.low:+.3f}, {d.high:+.3f}]{mark}")

    dependence = result.need_dependence()
    lines += [
        "",
        f"Need-dependence of typed admission: {dependence:.2f}",
        "  0.00 = every need got the same authored blocks, so a constant would do the same",
        "  job and the discipline earned nothing. This is falsifier 2.",
    ]
    if result.block_value:
        lines += ["", "Per-block counterfactual (compliance with the block minus without):"]
        for block_id, delta in result.block_value.items():
            mark = "" if delta.excludes_zero else "  (spans 0)"
            lines.append(
                f"  {block_id:>26}: {delta.delta:+.3f} [{delta.low:+.3f}, {delta.high:+.3f}]{mark}"
            )
    return "\n".join(lines)
