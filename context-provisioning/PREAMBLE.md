# Context Provisioning — Preamble

**Version:** 0.1 — preamble (hypothesis + testability, not yet a specification)
**Date:** 2026-07-26
**Status:** foundation document. Design decisions and deliverables downstream of
semantic-rag are expected to justify themselves against this doc.
**Companions:** [`../MISSION.md`](../MISSION.md) (what the project is *for*; CP is its
delivery discipline), [`FINDINGS.md`](FINDINGS.md) (live measurements),
[`../notebooks/context_provisioning_lab.ipynb`](../notebooks/context_provisioning_lab.ipynb),
[`../DECISIONS.md`](../DECISIONS.md), [`../GLOSSARY.md`](../GLOSSARY.md),
[`../reports/THESIS.md`](../reports/THESIS.md)

> **First live run: 2026-07-26.** Utilization is 30% and flat across fit; the budget knee
> is real and sharp; a 4.5× more accurate need model *lost* retrieval quality. CP-H0 is
> reformulated below; CP-H6 and CP-H3 are deprioritized on evidence.
>
> **CP-H1 was refuted, then reinstated — by fixing the instrument, not the argument.**
> Degrading the role rules appeared to show the gain was the path prefix, not the typing.
> Repairing the machinery (multi-label annotation, DECISIONS 0009; chunk-level relevance,
> DECISIONS 0010) reversed it: on chunk-level scoring the role boost is worth **+0.086**
> and the path prefix **+0.009**. Doc-level nDCG over 14 documents at ~0.98 recall was
> saturated and could not register the effect.
>
> **This is the most important thing CP has produced so far, and it is a methodological
> result, not a retrieval one:** the granularity of the metric decided which component
> looked load-bearing, and two of three headline conclusions were artifacts. It surfaced
> only because the must-not-help guardrail (§5) forced an inquiry into *why* A0 moved.
> See [`FINDINGS.md`](FINDINGS.md) §0.

---

## 1. Why this document exists

semantic-rag has produced a set of results that keep pointing past retrieval.
Role-aware admission, unknown-aware joins, path lineage, chronological layout, and
stratified evaluation are not really claims about vector search. They are claims about
*what should occupy a model's finite attention, and why*. Retrieval is one supplier of
that occupancy; authored instruction, tool output, prior turns, and derived summaries
are others, and today they are governed by nothing at all.

**Context Provisioning (CP)** is the name for the discipline that governs all of them
under one set of rules. This document states the hypothesis CP rests on, the axes along
which it can be falsified, and — in the most detail — what our instrumentation must
record for the refinement loop to be evidence-driven rather than taste-driven.

This is a preamble, not a specification. It is deliberately written before the spec so
that the spec is answerable to measurements rather than the reverse. The repo's existing
habit applies here too: *the reasoning is what protects the decision.*

---

## 2. The discipline in one paragraph

Context Provisioning is the discipline of deciding what enters a model's context, in
what form, in what order, and under what authority, within a budget, such that every
admission and every exclusion has a recorded reason. Its object is not a corpus and not
a prompt; it is the assembled window. Its optimization target is not similarity and not
volume; it is *fit* — the match between a typed statement of what the task needs and the
typed set of material actually provided. Its central method is stratified
counterfactual: every provisioning policy must have an off-switch, a stratum where it is
expected to win, and a stratum where it is expected to change nothing.

---

## 3. Vocabulary

CP defines its own terms. Where these overlap terms used elsewhere in the repo or in
prior internal drafts (§11), the definitions below govern within CP.

| Term | Definition |
|---|---|
| **Provision** | One admitted unit of context. Always typed, addressed, and attributed — never an anonymous string. |
| **Provision record** | The metadata carried by a provision: `origin`, `role`, `authority`, `provenance`, `confidence`, `cost`, `stability`. |
| **Need model** | The typed statement of what a task requires: which roles, which entities, which time range, how much latitude, what budget. CP's generalization of query intent — derived from the task, not only from a user string. |
| **Fit** | The match between the need model and the provisioned set. CP's optimization target. Distinct from relevance, which is per-item and similarity-shaped; fit is a property of the assembled window. |
| **Ledger** | The auditable record of every admit / demote / evict decision for one window, each with a cause and a reason. |
| **Layout** | The ordered slot structure of the window. Each slot declares an ordering policy (`score`, `chronological`, `structural`, `authority`, `stability`). |
| **Utilization** | The fraction of provisioned cost the run actually used — referenced, quoted, or acted on. Recoverable from the trace. |

Field vocabularies for the provision record:

| Field | Values | Governs |
|---|---|---|
| `origin` | `authored` \| `retrieved` \| `tool` \| `history` \| `derived` | Where the text came from |
| `role` | closed set, per provisioning domain | What the text is *doing* |
| `authority` | `governing` \| `advisory` \| `referential` \| `inert` | How the text may be treated |
| `provenance` | source id + offsets | Standoff address; never a copy |
| `confidence` | `[0,1]` | Annotation certainty |
| `cost` | tokens | Budget accounting |
| `stability` | `invariant` \| `role-scoped` \| `task-scoped` \| `turn-scoped` | Cache boundary and eviction order |

Two inherited invariants carry over from [`DECISIONS.md`](../DECISIONS.md) unchanged and
are treated as CP invariants, not as retrieval details:

- **Provisions never copy or rewrite source text.** Provenance is an address (0001, 0002).
- **The role taxonomy is closed per domain; only categorical values are open** (rejected
  alternatives list). Open-ended role drift destroys need modeling, which destroys fit.

---

## 4. Hypothesis

### 4.1 Primary — CP-H0

> **Fit, not volume or similarity, determines context quality.** A window provisioned to
> the typed shape of the need outperforms a window provisioned by similarity-and-truncation
> at equal or lower cost. The advantage is visible only per stratum; pooled it is noise.

Two halves matter equally. The first half is the performance claim. The second half is
the methodological claim, and it is the one semantic-rag has already paid for: pooled
"we beat the baseline" numbers hid the real effect until the A0–A5 strata split them
apart. CP inherits that lesson as a precondition, not a nicety.

**Reformulated 2026-07-26 on first evidence.** The original phrasing implied that higher
fit means a window is *used* more densely. It is not: utilization sat at 30% across the
whole fit range, because the model consumed about three provisions per need regardless of
how many matched. But 92% of what it consumed *was* role-matched. So:

> Fit predicts whether the provisions a run needs are **present within budget** — not how
> much of the window is consumed. Utilization is a budget instrument, not a quality one.

The "at equal or lower cost" half survived intact and is now the strongest measured claim
in the project: typed admission reached a higher ceiling on 30% of the untyped budget.

### 4.2 Supporting hypotheses

Each is stated with the observation that would falsify it. Each maps to exactly one axis
in §5 and one experiment family in the companion notebook.

| ID | Hypothesis | Falsified if |
|---|---|---|
| **CP-H1** | *Typing.* Admitting on what a span **does** (closed role taxonomy) beats admitting on similarity alone for needs that name a role, and is neutral for needs that don't. **Corollary added 2026-07-26: more roles per unit is not better** — typing must stay selective, because a role that matches everything discriminates nothing. | Role-typed admission fails to beat untyped admission on role-aligned strata at equal budget, *measured at the granularity the hypothesis is stated in*. |
| **CP-H2** | *Need modeling.* Typing the **need** is load-bearing; typing only the corpus is not. Provision-side annotation without need-side classification buys nothing. | Corpus-typed-only admission matches need-typed admission on role-aligned strata. |
| **CP-H3** | *Authority.* Separating governing from referential provisions is measurable, not merely hygienic: an explicit authority field reduces directive leakage from provisioned data at no cost to fit. | Authority annotation changes no outcome on adversarial strata while consuming budget. |
| **CP-H4** | *Budget.* Under a fixed budget, policy-ordered eviction dominates truncation, and the fit/cost curve is concave — there is a knee past which additional tokens buy nothing. | Fit rises monotonically and near-linearly with budget (i.e. "just add tokens" wins), or policy eviction is indistinguishable from truncation. |
| **CP-H5** | *Order.* With provision content held constant, layout changes outcomes. Order is an independent variable, not a presentation detail. | Content-identical windows in different orders score identically. |
| **CP-H6** | *Redundancy.* A material fraction of a real window is restatement across origins; collapsing it frees budget without reducing fit. | Cross-origin redundancy is negligible, or collapsing it costs fit. |
| **CP-H7** | *Latitude.* The fit-optimal amount of **procedural** provisioning depends on the model's reasoning capacity: for reasoning-capable models, provisioned procedure crowds out better internal search, so the optimal window skews evidence-heavy and procedure-light. | Procedure density shows no interaction with model class. |

Verdicts as of the 2026-07-26 run, in full in [`FINDINGS.md`](FINDINGS.md): H1, H2, H4,
H5 supported (H1 with a guardrail failure on A0); H0 reformulated; H6 not supported on
the retrieval side; H3 unmeasurable against a compliance floor already at zero; H7
untested. CP-H4 turned out to be the load-bearing one rather than the speculative one.

---

## 5. Axes of testability

An axis is a knob we can turn independently, a metric that responds to it, and a pair of
strata where the effect must and must not appear. If a proposal cannot be placed on an
axis, CP has no way to judge it and it does not ship.

| Axis | Knob | Responding metric | Must help | Must **not** help |
|---|---|---|---|---|
| **A. Typing** | typed vs untyped admission | role fit, nDCG@k | C1, C3 | C0 |
| **B. Need modeling** | need classifier: off / heuristic / model-backed | classifier accuracy, role precision | C1, C2, C3 | C0 |
| **C. Authority** | authority gate off / on | directive-leak rate, fit delta | C5 | everything else (must be cost-neutral) |
| **D. Budget** | budget sweep × eviction policy | fit@cost curve, knee position, ledger loss | C6 | — (curve shape is the result) |
| **E. Layout** | ordering policy per slot | order tau, first-relevant rank | C4 | C0 |
| **F. Redundancy** | complementarity threshold | redundancy rate, freed budget | C3, C4, C6 | C0 |
| **G. Latitude** | procedure density × model class | task success, over/under-compliance | interaction term | main effect alone |

The "must not help" column is the load-bearing one. It is the guardrail that caught the
suspicious A0 gains earlier in this project, and it is what separates a discipline from a
sales pitch. A policy that improves *everything* is either mismeasured or is a general
improvement wearing a costume.

**Added 2026-07-26 — the granularity rule.** Every axis must declare the *granularity* at
which its effect is claimed, and be scored there. CP-H1 is a claim about which retrieval
*units* are admitted, and scoring it on deduplicated document ids reversed its sign. A
metric that cannot resolve the phenomenon does not return a weak result; it returns a
confident wrong one. Concretely: if a policy operates on units finer than the scoring
unit, or the scoring metric is near saturation, the axis is not yet testable.

### 5.1 Context strata (C0–C6)

The stratification axis for CP, analogous to (but broader than) the A0–A5 axis-alignment
buckets used for retrieval.

| Stratum | Need shape | Expected to reward |
|---|---|---|
| **C0** | Trivial / single-source | *Nothing.* The over-engineering guard. Gains here are suspicious and get forensics. |
| **C1** | Role-targeted ("what constrains X") | Typing, need modeling |
| **C2** | Categorical / entity-bounded ("everywhere we use X") | Gate/preference admission, vocabulary expansion |
| **C3** | Role-diluted source (one document mixing several roles) | Multi-role addressing, redundancy collapse |
| **C4** | Historical / evolutionary ("why is it this way") | Sequence expansion, chronological layout |
| **C5** | Authority-adversarial (provisioned data contains directives) | Authority separation |
| **C6** | Long-horizon (need crosses a budget or compaction boundary) | Eviction policy, ledger loss accounting |

C5 and C6 have no analogue in the existing golden sets and must be authored. They are the
two strata where CP claims something the retrieval thesis never did.

---

## 6. Instrumentation

This is the section the rest of the document exists to support. CP is refined by reading
instruments, so the instruments come first — before the specification, before any
policy is defended, and before any deliverable adopts a default.

The design rule for all of them: **an instrument records decisions, not just outcomes.**
Outcome-only measurement tells us a window scored badly. Decision records tell us which
provisioning choice to change.

### 6.1 The provision ledger

**Records.** For one assembled window: every candidate provision, its full provision
record, and its disposition — `admitted`, `demoted`, `evicted`, `quarantined` — with a
`cause` (a policy name) and a `reason` (human-readable).

**Answers.**
- Why is this material in the window, and why is that material not?
- Which policy is responsible for each exclusion? (`cause` is the policy; without it,
  eviction is unattributable.)
- What did we lose? Cross-referenced against ground truth, ledger entries become the
  false-negative metric — the direct generalization of `rel_drops`.
- What is the marginal contribution of each policy? Ledger entries grouped by cause give
  a per-policy budget spend and a per-policy loss.

**Unblocks.** Every eviction and eviction-adjacent decision in CP. Nothing about budget,
compaction, or authority can be argued without it.

**Status.** *Partial.* `RetrievalResult.audit` and `GatePreferenceJoin`'s
`{dropped, chunk_id, cause, reason}` entries are a working ledger for the retrieval
supplier, including the crucial `cause="gate"` vs `cause="rank"` distinction. Missing:
authored, tool, history, and derived origins; the `authority` and `stability` fields; and
any notion of a window as the unit of record.

### 6.2 Utilization trace

**Records.** For each provision, whether the run referenced it — cited, quoted, opened,
or acted on — recoverable from the output and the tool trace.

**Answers.**
- What fraction of provisioned tokens was dead weight? (Utilization is the context
  analogue of recall@k, and no current harness reports it.)
- Which *sources* are habitually unused? This is the question everyone with a large
  standing instruction set has and nobody can answer: *what does this file actually buy?*
- Does utilization vary by stratum, or is dead weight uniform? Uniform dead weight is a
  budget problem; stratified dead weight is a routing problem.

**Unblocks.** Removal decisions. Without utilization we can add provisioning policies but
never retire one, which is how context sets rot.

**Status.** *Prototyped 2026-07-26.* The lab provisions a numbered window and asks the
answering model which provisions materially supported its answer; utilization is
`|used| / |admitted|`. First measurement: **30% utilization, 70% dead weight, flat across
the fit range, with 92% of used provisions role-matched.** That single measurement
reformulated CP-H0 (§4.1) and drives the top item in [`FINDINGS.md`](FINDINGS.md) §7 —
the window is roughly three times larger than the run consumes. Still a proxy:
self-reported attribution, not counterfactual, and retrieval-side only.

### 6.3 Fit matrix

**Records.** Need-model roles against provisioned roles, per query and per stratum: a
confusion matrix rather than a scalar.

**Answers.**
- Is fit failing because the need was mistyped, or because the right material was not
  found? These have opposite fixes and a scalar cannot distinguish them.
- Which roles are systematically over-provisioned? (A role that appears in every window
  regardless of need is either a default or a bug.)
- Is the need classifier or the annotator the binding constraint?

**Unblocks.** The classifier-vs-annotator investment split. The existing evidence —
classifier accuracy 0.167 → 0.738 under a model-backed classifier, while the model-backed
*annotator* still costs pooled nDCG — is exactly this question answered once, for one
supplier. CP needs it answered continuously, for all suppliers.

**Status.** *Partial.* `role_precision`, `role_recall`, and `classifier_acc` exist per
query and per bucket in the harness. They are aggregates, not a matrix.

### 6.4 Budget accounting

**Records.** Token cost decomposed by `role × origin × authority × stability`, plus the
fit achieved, for every window.

**Answers.**
- Where does the budget actually go? Almost certainly not where anyone predicts.
- What is the fit/cost curve, and where is its knee? (CP-H4 lives or dies here.)
- What fraction of the window is `invariant`-stability material that could be cached
  across all runs versus re-provisioned every turn? This is a direct cost and latency
  number, not a quality argument.
- Does eviction policy beat truncation, holding retrieval constant?

**Unblocks.** Every budget default, the caching layout, and the compaction contract.

**Status.** *Partial, and already the highest-yield instrument.* `_apply_budget` implements
a fair word cap; the lab adds a fit/cost curve by retrieving once and varying only the
budget. First measurement: the knee is real — marginal return collapses from +0.099 to
0.000 nDCG per 100 words past ~150w, and typed admission reached a *higher* ceiling on 30%
of the untyped budget. Missing: decomposition by class, and any eviction policy other than
"stop when full" — truncation is still the only policy measured.

### 6.5 Redundancy map

**Records.** Pairwise similarity between provisions, annotated with whether the pair
crosses an origin boundary.

**Answers.**
- How much of a real window is restatement? Same-origin restatement is a retrieval
  problem; cross-origin restatement is a provisioning problem and nobody looks for it.
- Is the redundancy *declared* (deliberate repetition of an invariant) or accidental?
  CP's rule: repetition must be verbatim and declared, or it is redundancy.
- How much budget does collapsing it free, and does fit survive?

**Unblocks.** The complementarity threshold, and the argument for cross-layer dedup at
all.

**Status.** *Exists for one supplier; that supplier returned a negative result.*
`redundancy_rate` over annotated `duplicate_clusters` plus the `reinforces`-partner
collapse in the temporal retriever. Direct measurement 2026-07-26: **0.84% of provisioned
words recoverable** (3 near-duplicate pairs in 1080), and the three hits were near-miss
distinct facts, not restatements. Same-origin redundancy is not a problem worth solving
here. The cross-origin claim is untouched and still requires ledger origins.

### 6.6 Authority log

**Records.** Every provision carrying directive-mood content at an authority level below
`governing`, and every downstream behavior change attributable to one.

**Answers.**
- How often does provisioned data actually contain instructions? (Base-rate question.
  Unknown today, and CP-H3 is unarguable without it.)
- Does declaring authority change behavior, or is it decoration?
- What is the cost of the authority annotation pass itself?

**Unblocks.** Whether authority is a field CP carries or a concern CP declines. This is
the one axis where a negative result is genuinely useful: if declared authority changes
nothing, we drop a field from every provision record.

**Status.** *Prototyped 2026-07-26; blocked on a floor effect.* Base rate measured:
**13.2%** of admitted provisions carry directive mood, so exposure is real. Effect not
measured: a synthetic C5 probe injecting a directive into a real window produced **0/10
compliance in both the declared and undeclared conditions**. The negative result is the
useful part — building an authority pass now would optimize a metric pinned at zero. The
probe needs to be harder before the field earns a place in the provision record.

### 6.7 Counterfactual replay

**Records.** The same needs, the same corpus, one axis changed, everything else pinned.

**Answers.**
- Does this policy earn its keep, on which stratum, and at what cost?
- Do two policies interact, or are their gains additive? (Additivity is assumed far more
  often than it is checked.)

**Unblocks.** All of §5. An axis with no off-switch is not an axis.

**Status.** *Exists and is the strongest instrument in the repo.* The experiment registry,
the ablation groups, the shared corpus, and the shared golden set are exactly this
machinery. CP's requirement is that new policies enter through it rather than around it.

### 6.8 Instrument coverage summary

| Instrument | Status (2026-07-26, post-fix) | Blocking hypothesis |
|---|---|---|
| **Granularity-matched scoring** | **New — chunk-level relevance (DECISIONS 0010). Populated for 12/47 queries; A0/A2/A5 have none.** | **CP-H1 — and it reversed the verdict** |
| Provision ledger | Partial — retrieval supplier only | CP-H4, CP-H6 |
| Utilization trace | Prototype — self-reported; now corroborated by `chunk_prec` = 0.108 | CP-H0, CP-H4 |
| Fit matrix | Partial — aggregates, not a matrix | CP-H1, CP-H2 |
| Budget accounting | Partial — curve exists on both metrics, no eviction policy | CP-H4 |
| Redundancy map | Partial — same-origin measured, answer was no | CP-H6 |
| Authority log | Prototype — base rate only, effect unmeasurable | CP-H3 |
| Counterfactual replay | Complete | all |

The instrument added last is the one that mattered most, and it was not on the original
list at all. That is worth recording as a lesson about the list: **CP's instrument
inventory was written from the supplier's point of view (what can we record?) rather than
the hypothesis's (at what granularity is the claim stated?).** The granularity row exists
to stop that recurring.

The original build order put the utilization trace first because it gated the primary
hypothesis. It did, it was built, and it redirected the work — so the current order is
driven by evidence rather than by blocking structure. See [`FINDINGS.md`](FINDINGS.md) §7
(easy wins) and §8 (build order): retune `k` and the budget, promote `full_join` to
default, run A0 forensics, then add ledger origins.

---

## 7. CP as the meta-design for semantic-rag

The claim that CP is foundational rather than adjacent rests on this table. Each existing
concept is a *special case* of a CP rule, obtained by fixing the supplier to "retrieval."

| semantic-rag concept | CP generalization |
|---|---|
| Standoff spans over immutable source | Provisions never copy or rewrite source; provenance is an address |
| Closed rhetorical taxonomy per `doc_type` | Closed role taxonomy per provisioning domain |
| Query-side role classification is mandatory | Need modeling: the need is typed in the same taxonomy as the provisions, always |
| Multi-vector-per-role | A provision is addressable under several roles without multiplying its cost |
| Path-prefixed embedding | A provision carries its lineage; context is part of the unit, not adjacent to it |
| Gate vs preference, unknown-aware | Admission is stratified, never filtered on absence; every exclusion is a ledger entry |
| Relaxation ladder | Starvation is a failure mode; policies degrade audibly rather than return an empty window |
| Temporal four-stage pipeline | The general provisioning pipeline: anchor → expand → collapse → lay out |
| Routed retrieval, not a monolith | Provisioning policy is selected per need; the default policy is the cheap one |
| Stratified A0–A5 evaluation | Stratified C0–C6 scorecard |
| `rel_drops` | Ledger loss: anything CP removed that the run later needed |
| Cache-backed LLM stages | Provisioning decisions are reproducible; a window is rebuildable from its ledger |

Read downward, the table is a reading of what this project has already learned. Read
upward, it is a set of constraints on everything built next.

---

## 8. What CP asks of deliverables

Applies to [`semrag-langchain`](../../semrag-langchain) and to anything downstream.

1. **Emit ledger entries, not just results.** A retriever that returns documents without
   dispositions cannot be evaluated by CP. The existing audit trail on
   `GatePreferenceRetriever` is the model to follow.
2. **Carry provenance as an address.** No component copies or rewrites source text.
3. **Declare the stratum.** Every policy states where it should help and where it must
   not, and ships a golden subset for both.
4. **Treat budget as an input, not a downstream truncation.** A component that ignores
   budget and lets the caller cut the tail has moved the eviction decision somewhere
   unauditable.
5. **Ship the off-switch.** Every policy has a flag the eval can flip. This is already
   the ablation contract; CP makes it a condition of shipping.
6. **Route by default.** The monolith is the anti-pattern, and it is the finding this
   project has repeated most often: role-aware admission *hurts* relational needs.
7. **Carry authority explicitly** while §6.6 is open. If the authority log shows no
   effect, we remove the field on evidence rather than on preference.

---

## 9. Falsification

CP should be abandoned or substantially rewritten if the instruments show:

- **Fit does not predict outcome.** If windows with high role fit do not produce better
  results than similarity-and-truncation windows at equal cost, CP-H0 fails and the
  typing apparatus is ceremony. *Partially triggered 2026-07-26: fit does not predict
  utilization. It survived because typed admission still beat untyped at 30% of the
  budget — but the original phrasing was wrong and has been rewritten (§4.1), which is
  the mechanism working as intended.*
- **The knee does not exist.** If fit rises with budget indefinitely, the right answer is
  a bigger window, and CP's eviction machinery is solving a disappearing problem.
  *Not triggered: the knee is sharp, at ~144 words for typed admission.*
- **Typing does not transfer.** If closed role taxonomies cannot be authored for a new
  domain in reasonable time, CP is a technique for corpora we control, not a discipline.
- **Utilization is already high.** If real windows show little dead weight and little
  cross-origin redundancy, the provisioning problem is smaller than assumed and CP should
  shrink to a ledger plus a scorecard.

Recording these now is the point. A discipline that cannot say what would refute it is a
style guide.

---

## 10. Open questions

1. **Taxonomy authorship at scale.** CP requires a closed role set per domain. Who writes
   it, how is drift detected, and does a per-repository adapter (the `DomainAdapter`
   shape) generalize to arbitrary provisioning domains?
2. **Annotation timing and cost.** Corpus annotation happens once, offline. Tool output
   and turn history arrive at runtime. The existing split — cheap heuristics per unit,
   model-backed classification once per need — is the working hypothesis, but the cost
   model has not been measured under runtime conditions.
3. **Multi-turn accumulation.** Is prior turn history an accumulating layer or a
   re-selected supplier? CP's span model implies the latter: history is a provision log
   and each turn re-provisions from it. That is a strong claim and it is untested.
4. **Constraint accumulation.** Governing provisions union across layers; attention to
   any one of them presumably degrades as the set grows. Is there a constraint budget
   distinct from the token budget?
5. **Does the ledger scale?** A per-window ledger over a large candidate pool may exceed
   the window it describes. Sampling, aggregation, or retention policy is unresolved.
6. **Where does tool-schema text live?** Tool and function descriptions are read as
   governing instructions but are authored as reference material. They are currently
   outside every taxonomy in this project.

---

## 11. Lineage

CP's methodology was informed by two internal drafts that worked the authored end of the
same problem — a prompt stylistics specification and a prompt design notation — both in
this repo's root. Three commitments carried over and are acknowledged here rather than
inherited as vocabulary:

- **Typed units over prose blobs.** Both drafts argued that a unit of context should
  declare what it is doing. CP extends the argument past authored text to every supplier,
  which is the step neither draft took.
- **Layered precedence with explicit merge.** Both drafts observed that context arrives
  in layers of differing stability and that the merge must be stated rather than left to
  positional accident. CP's `stability` and `authority` fields descend from that
  observation.
- **Criteria inverted into evaluation.** Both drafts treated success criteria as
  simultaneously an instruction and a rubric. CP generalizes this to policies: a
  provisioning policy that cannot be inverted into a check does not ship.

CP does not adopt either draft's terminology, block names, or parameter sets, and neither
draft is a dependency. Where their terms and CP's terms appear to overlap, the definitions
in §3 govern within CP. Those documents describe how authored prose should read; CP
describes what should be in the window at all — including that prose, and including
everything around it that nobody has been governing.
