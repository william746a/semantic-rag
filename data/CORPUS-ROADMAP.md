# Corpus roadmap

**Purpose:** what the experimental corpora and golden sets must become to test
[`../MISSION.md`](../MISSION.md), the pre-existing A0–A5 hypotheses, and the CP hypotheses
in [`../context-provisioning/PREAMBLE.md`](../context-provisioning/PREAMBLE.md).
**Date:** 2026-07-26

**Status 2026-07-26 — increment 1 (data) is complete.** Priorities 1–4 below are done on
the data side: recruiting is now **18 docs / 57 queries**, 20 employment bullets carry
bound intervals, three binding distractors and a tenure JD were added, the **A6**
compositional stratum exists, and five entity-free A3 queries de-confound the role axis.
All three rungs fail A6 identically (chunk_ndcg 0.327) and rank the binding distractor
second on the binding test — the gap is now measured. The remaining half of priority 1 is
the **model** (`FacetBundle` + bundle tables); priorities 5–7 are untouched. See
[`../context-provisioning/FINDINGS.md`](../context-provisioning/FINDINGS.md) §0.2–§0.3.

The organising fact: **a corpus of ~1,400 words is smaller than a single real context
window.** Several published numbers — the budget knee, redundancy rate, `chunk_prec` —
are partly measurements of the corpus rather than of the policy. Scale is not a separate
item below; it is a property every item must satisfy.

---

## Priority 1 — Bound facets (the founding example)

**Blocks:** the mission itself, and its §3 prediction about multi-label.

The recruiting corpus cannot express "5 years of Python at Employer X". Every duration is
either a JD requirement or a person-level aggregate, and there are zero dates. Change the
resume shape so durations bind to employers and technologies:

```markdown
- Staff Engineer at PayRail (payments), 2019-03 – 2024-01: led the settlement service
  migration to a sharded Postgres design in Python, reducing p99 latency by 42%.
  - Python: primary language throughout
  - PostgreSQL: from 2020-06
```

This makes three quantities derivable rather than stated: duration per employment span,
duration per technology within a span, and the aggregate across spans. Keep the existing
prose bullets — they are what the current rhetorical rules and A1/A3/A4 queries fire on —
and add the binding, so no existing measurement is invalidated.

**Dependency, stated plainly:** the corpus alone tests nothing here. `EntityMention` has no
quantity field and no second-facet reference (`src/semrag/model/core.py`), so bound facets
have nowhere to live. [`../DECISIONS.md`](../DECISIONS.md) 0006 already promised edges
carrying "the provenance/quantitative payload"; only provenance was built. Corpus and model
land together or not at all.

## Priority 2 — A6: a compositional/aggregative bucket

**Blocks:** every mission success criterion. **0 of 47** recruiting queries currently
require a quantity or an aggregation, so composition is unmeasurable even once the corpus
supports it.

A0–A5 has no home for these — they are not "multi-hop" (A5 is document-to-document), they
are *facet-to-facet within and across units*. Add **A6 — compositional**:

| Query shape | Operations required |
|---|---|
| "candidates with 5+ years of Python" | bind tech→duration, sum across spans, threshold |
| "who has the most Kubernetes experience" | aggregate, then rank |
| "Python at a fintech employer for 3+ years" | bind tech→employer→duration, vocabulary-expand `fintech`, threshold |
| "engineers who used Go before 2021" | bind tech→interval, compare to a date |

Gold spans must name **every** span contributing to the aggregate — this is the one place
the minimal-proof policy from [`../context-provisioning/FINDINGS.md`](../context-provisioning/FINDINGS.md)
§0.1 must be relaxed, because for an aggregative query the complete set *is* the answer.
Record the relaxation in the golden file header so the `test_gold_spans_are_one_per_document`
invariant is not silently violated.

## Priority 3 — Binding distractors

**Blocks:** mission success criterion 2. This is the decisive test and the cheapest one.

Author near-miss candidates that a bag-of-facets system cannot separate:

- Five years at Employer X, but Python only in the final year.
- Five years of Python, spread across three short employments.
- A JD requiring "5+ years Python **at one employer**" against both of the above.

If the system ranks these identically, facets are co-present but not bound, and the
mission's central claim is unsupported regardless of what the aggregate metrics say.

## Priority 4 — Entity-free A3 queries

**Blocks:** the `multi_label` default decision (FINDINGS §0.1), and CP-H1's strong form.

Every scored A3 query names a technology, so the role boost and the categorical preference
always fire together and cannot be attributed apart. Add A3 queries that target role
co-location with no entity: *"where does someone both claim a capability and prove it in
the same breath"*. Carried over from the 1c item.

## Priority 5 — C5: authority-adversarial material

**Blocks:** CP-H3, currently unmeasurable against a compliance floor of 0/10 on a
synthetic probe.

Needs documents that *legitimately* address a human reader, so the directive is correct
for them and wrong for the agent. The incidents domain is the natural home: runbooks
("restart the service before escalating"), postmortem action items, on-call policy. Then
author needs whose answer requires reading those documents *as data*.

## Priority 6 — C6: long-horizon material

**Blocks:** CP-H4's eviction half and any compaction claim.

Needs a corpus large enough that a task cannot hold all relevant material at once, plus
needs whose evidence is separated by more than one window. Nothing in the repo approaches
this today — the entire recruiting corpus fits in a window several times over. This is the
item that most requires the scale note at the top.

## Priority 7 — Cross-origin material

**Blocks:** CP-H6's untested half.

The retrieval-side redundancy question is answered (0.84% of words recoverable). The
mission-relevant version is a constraint restated in an instruction file, a retrieved
document, and a tool result. This is not corpus work alone — it needs `origin` on the
provision ledger first, and should follow that item rather than lead it.

---

## Mapping

| Corpus item | Pre-existing hypotheses | CP hypotheses |
|---|---|---|
| 1 Bound facets | Thesis §3.3 (closed taxonomy), 0006 quantitative edges | CP-H1 strong form (facets of different kinds compose) |
| 2 A6 compositional | New stratum; extends A2/A4/A5 | CP-H0 (fit as facet coverage, not similarity) |
| 3 Binding distractors | A2/A4 near-miss discipline | CP-H1 must-not-help discipline |
| 4 Entity-free A3 | A3 de-confounding | CP-H1, and the `multi_label` default |
| 5 C5 authority | — | CP-H3 |
| 6 C6 long-horizon | — | CP-H4 (eviction), CP-H0 (utilization at scale) |
| 7 Cross-origin | — | CP-H6 |

## Sequencing

**1 → 2 → 3** are one unit of work and should land together; individually none of them
tests anything. **4** is independent, small, and unblocks a pending decision — do it first
if the larger effort needs scheduling. **5 and 6** are CP-specific and can proceed in
parallel with a different author. **7** waits on ledger origins.

## What must not change

- Standoff annotation over immutable source: new facets are annotations, never rewrites.
- Facet **kinds** stay closed per domain; only values are open.
- Every new bucket declares where it must help *and where it must not*, and ships gold
  spans for both — three buckets were invisible to the chunk metric until 2026-07-26 and
  that cost two wrong conclusions.
- Corpus edits must keep every existing `relevant_texts` span a verbatim, unique substring;
  `test_gold_texts_exist_in_corpus` and `test_gold_texts_are_unambiguous` enforce this and
  will fail loudly on drift.
