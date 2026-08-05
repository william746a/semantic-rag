# Running the unification experiment live

**Status:** machinery built and tested 2026-08-05; **never run against a model.** Every
number the instruments have produced so far comes from stubs and is a wiring check, not a
result. This file is the pre-registration: what will be run, what each outcome means, and
what would make the claim fail. Written before the run on purpose — deciding what counts
as support after seeing the numbers is how the other three wrong conclusions happened.

## The claim under test

> One admission discipline should govern authored and retrieved context alike.

Not "share a budget" — FINDINGS §0.8 already priced that, and it is arithmetic. The claim
is that the **right amount and choice of authored context varies by need**, so it must be
decided per need by a policy rather than once by a constant.

| Condition | What it is | What it can express |
|---|---|---|
| `partitioned` | authored block reserved, inviolable | one fixed split, chosen once |
| `unified` | one budget, score-ordered, authored evictable | one fixed priority, chosen once |
| `typed` | authored admitted by fit to *this* need | a different split per need |

## Prerequisites

1. `OPENROUTER_KEY` in the workspace `../.env`. Completions are disk-cached in
   `.llm-cache/`, so a re-run is free and a partial run resumes.
2. **MiniLM, not the hashing embedder** (`huggingface.co` must be reachable — ROADMAP §7).
   Retrieval quality changes which evidence is in the window, which changes what there is
   to comply about.
3. Budget for roughly `3 conditions × 12 needs` = **36 calls** for the main run, plus
   `8 blocks × ~4 needs × 2 arms` ≈ **64 calls** for `--blocks`. Under 120 calls total.

## Order of operations

```bash
# 0. Validate the judge BEFORE believing any judge verdict.
#    Deterministic checks are covered by unit tests; a judge is not.
python -c "from semrag.eval.compliance import *; \
  needs = load_compliance_needs('recruiting'); \
  from semrag.llm import build_llm_client; \
  print(judge_agreement(JudgeCheck('no_requirement_as_accomplishment', build_llm_client()), needs))"

# 1. The main experiment.
semrag unification facet_join --budget 400 --k 25 --llm

# 2. The per-block counterfactual: what does each instruction actually buy?
semrag unification facet_join --budget 400 --k 25 --llm --blocks
```

**If judge agreement is below ~0.8, stop.** Fix the rubric or drop the judge checks and
run on the deterministic three. A judge that cannot reproduce hand labels is an instrument
that cannot resolve the phenomenon, and this project has published three conclusions from
exactly that.

## What each outcome means — decided in advance

**Falsifier 1 — no compliance effect.** If `block_value` shows every block's interval
spanning zero, authored context buys nothing measurable here. Then there is nothing to
unify and the claim fails, *provided* the positive control passed: the stub in
`tests/test_unification.py::ObedientModel` produces +1.000 [+1.000, +1.000] for the blocks
it obeys, so the instrument can see an effect of that size at this n. A null against a
working instrument is a real null.

**Falsifier 2 — need-independence.** `need_dependence` is the share of needs whose typed
admission differs from the modal selection. **It is already 0.58 on structure alone**, no
model required: the typed policy does vary by need. So falsifier 2 is *not* triggered, and
that half of the claim survives without spending a call. What remains untested is whether
varying by need actually *helps*.

**Support** requires `typed` to beat both others on compliance with an interval excluding
zero, while spending fewer authored words than `partitioned`. That is the whole claim: the
same or better behaviour for fewer tokens, achieved by choosing per need.

**The most likely uninteresting outcome**, and it should be called early: all three
conditions score near 1.0 because the model complies whether or not it is told to. That is
the C5 floor effect (FINDINGS §3.2, 0/10 in both conditions) reappearing on a different
axis. If the `partitioned` condition scores above ~0.9, the instructions are not binding
and the need set needs harder cases before any of this means anything.

## Known limits, stated before the run

- **n = 12 needs.** Per-block intervals will be wide. `scope="governed"` scores each block
  against only the needs it governs (3–5 each), which is the powerful comparison; the
  pooled version needs several times the sample. Expect to resolve large effects and
  nothing subtle. If the headline result lands with an interval spanning zero, the answer
  is more needs, not more conditions.
- **The deterministic checks are blunt.** They see whether an answer named an employer or
  showed its intervals, never whether it presented a requirement as an accomplishment.
  Two of the five checks are judge-only for that reason.
- **The compliance need set is authored against this instruction file.** A block that
  governs nothing in the need set reports as untested rather than worthless —
  `data-not-instructions` is deliberately in that state, and if the counterfactual ever
  reports a *value* for it, the instrument is wrong.
- **One model, one day.** Compliance is a property of the model as much as the window.
  A single-model result is a data point about that model's instruction-following, and the
  cross-model question (CP-H7) is untouched.

## What to record

Add a FINDINGS §0.9 with: judge agreement, the three condition rates with intervals,
`need_dependence`, the per-block table, and — whatever the outcome — the answer to
*"what does this instruction file actually buy?"*, which CONTRIBUTIONS §3.4 lists as a
distinctive contribution and which nobody has been able to produce.
