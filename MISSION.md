# Mission

**Status:** foundation. This document states what semantic-rag is *for*. Where it and any
other document disagree about direction, this one governs.
**Date:** 2026-07-26
**Companions:** [`context-provisioning/PREAMBLE.md`](context-provisioning/PREAMBLE.md) (the
meta-design), [`DECISIONS.md`](DECISIONS.md) (settled invariants),
[`data/CORPUS-ROADMAP.md`](data/CORPUS-ROADMAP.md) (what the testbed needs next).

---

## 1. The founding example

> *"5 years of Python at Employer X."*

One span. Read it the way a person does and it is simultaneously:

- a **duration** — five years
- a **technology** — Python
- an **employer** — X, and by extension an industry, a seniority, a period
- an **employment episode** — one interval in a career
- **evidence** — a fact offered as proof, not a claim or an aspiration

A conventional retriever collapses all of that into one point in embedding space and
answers by proximity. It can find text *about* Python at Employer X. It cannot answer
"who has five or more years of Python", because that requires knowing which quantity
attaches to which technology, and adding it up across spans that were never adjacent.

**That gap is the project.**

## 2. Mission

> **semantic-rag exists to test whether retrieval gets materially more accurate when a
> retrieval unit carries several typed, *bound* facets, and a query is answered by
> matching and composing over those facets rather than by similarity to the unit as a
> whole.**

Three words are load-bearing.

**Typed.** A facet has a kind — duration, technology, employer, rhetorical role, time —
and each kind supports different operations. A duration can be summed and compared; an
employer can be matched and expanded through a vocabulary; a rhetorical role can be
required or excluded. Collapsing them into one undifferentiated label set throws away
exactly the structure that makes the query answerable.

**Bound.** Facets on a unit are not a bag. `{Python, 5 years, Employer X}` is ambiguous:
five years *of what*, *where*? The claim requires tuples — `(technology=Python,
duration=5y, employer=X)` — because the binding is what distinguishes a candidate with
five years of Python from one who spent five years at X and touched Python last quarter.
**Binding is the hard part, and it is where bag-of-metadata systems fail.**

**Composing.** The payoff is operations similarity search cannot perform: constrain on one
facet, aggregate over another, and rank by the result. "Five or more years of Python at a
fintech employer" is a filter, a sum, and a vocabulary expansion in one question.

## 3. What this reframes

Everything the project has built is a **partial implementation of one facet kind**:

| Existing work | Facet kind it implements | What is missing against the mission |
|---|---|---|
| Rhetorical roles (`Evidence`, `Skill`, …) | *What the span is doing* | Tags with no values; nothing to compose |
| Pipeline B entity graph | *What the span is about* | Values but no quantities; [`DECISIONS.md`](DECISIONS.md) 0006 promised edges carrying "the provenance/quantitative payload" and only provenance was built |
| Temporal metadata | *When* | Document/chunk authoring time, not durations bound to a facet |
| Path-prefixed embedding | *Where in the document* | Structural lineage, not semantic binding |
| Context Provisioning | *How units reach the window* | Correct meta-design; its `provision record` is already a facet bundle |

The mission is not a new direction. It is the direction the pieces were always
approximating, stated plainly enough to judge them against.

### It also explains a negative result

Multi-label annotation (DECISIONS 0009) was expected to pay and did not — pooled it is a
wash. The mission says why: **we multi-labelled along a single facet kind.** Two rhetorical
roles on one chunk *compete* for the same soft boost, so adding the second dilutes the
first. Facets of *different* kinds do not compete; they intersect, and each additional
one narrows the candidate set instead of blurring it.

That is a falsifiable prediction, and it is the first experiment the mission generates:
**multi-labelling within a facet kind should be neutral-to-negative; multi-facet binding
across kinds should be strongly positive.** If both come out flat, the mission is wrong.

## 4. What the mission requires that does not exist

Verified against the current repo, not assumed:

| Layer | Gap | Status |
|---|---|---|
| **Corpus** | No duration was bound to a technology or an employer; zero dates. | **Closed 2026-07-26.** 20 employment bullets carry bound intervals; duration per employment and per technology is now derivable. Three binding distractors added. |
| **Eval** | 0 of 47 queries required a quantity or an aggregation. | **Closed 2026-07-26.** The A6 compositional stratum exists and **all three rungs fail it identically** (chunk_ndcg 0.327, chunk_recall 0.300). |
| **Model** | `EntityMention` carried no quantity and no relation to a second facet, so facets could not be bound. | **Closed 2026-07-26.** `FacetBundle` + bundle tables + `CompositionJoin` (DECISIONS 0011). A6 doc nDCG **0.555 → 0.966**; the binding query goes from unranked to rank 1; every other bucket moves **+0.000**. |

The founding example was, until 2026-07-26, *unrepresentable* in its own testbed at all
three layers — not unsupported, unrepresentable. **All three are now closed**, and the
claim has its first direct evidence: on *"5 or more years of python at a single employer"*
every pre-binding rung ranked the distractor second with the correct answer outside the
top six; `facet_join` ranks the correct answer **first** and demotes the distractor,
because their facets are identical and only one document's facets are *bound*. See
[`context-provisioning/FINDINGS.md`](context-provisioning/FINDINGS.md) §0.3–§0.4.

Criterion 4 (gains on compositional strata, nothing on the guardrail) also holds: A6
+0.024 chunk / +0.411 doc nDCG, and **+0.000 on every one of A0–A5**.

## 5. What success looks like

The mission is validated when, on a corpus that can express bound facets:

1. A query that constrains one facet and aggregates another is answered correctly, and a
   similarity baseline plus metadata filtering is not.
2. **Binding distractors are handled**: a candidate with five years at X who used Python
   briefly ranks below one with five years of Python, where a bag-of-facets system ranks
   them equally.
3. Multi-facet binding beats multi-label-within-a-kind on the same units — the §3
   prediction.
4. The gains appear on compositional strata and **not** on the unaligned guardrail, per
   [`context-provisioning/PREAMBLE.md`](context-provisioning/PREAMBLE.md) §5.

The mission is refuted if bound facets cannot be extracted reliably enough to compose on,
or if composition gains vanish once a strong baseline is given the same metadata as flat
filters.

## 6. What this does not change

The settled invariants in [`DECISIONS.md`](DECISIONS.md) all survive and most become more
important, not less:

- **Standoff annotation over immutable source** (0001, 0002). A facet is an annotation
  over a span, never a rewrite. Binding adds structure *between* annotations; it never
  edits text.
- **Closed facet kinds, open values** (rejected-alternatives list). The *kinds* stay
  closed per domain — that is what makes need decomposition possible. Only values are open.
- **Soft over hard, absence is unknown** (0008). Composition multiplies the ways an
  extractor can fail. A missing duration must degrade to unknown, never to exclusion.
- **Eval-first, stratified, with a must-not-help column** (T001, preamble §5). The
  mission raises the ceiling; it does not lower the standard of proof. Two of this
  project's headline conclusions were already metric artifacts — see
  [`context-provisioning/FINDINGS.md`](context-provisioning/FINDINGS.md) §0.

## 7. The one-paragraph version

Retrieval systems treat a passage as a point and a query as a direction. semantic-rag
treats a passage as a bundle of typed, bound facets and a query as a set of constraints
over them — some matched, some summed, some expanded through a controlled vocabulary. The
wager is that a great many real information needs are compositional ("five years of Python
at a fintech employer", "the caveat that applies to this procedure on this version") and
that answering them requires the *binding* between facets, not merely their co-occurrence.
Everything else in this repository — rhetorical roles, the entity graph, temporal
retrieval, context provisioning — is one facet kind or one delivery mechanism in service
of that wager.
