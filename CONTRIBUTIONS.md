# Potential Contributions

**Date:** 2026-07-26
**Purpose:** what this project could offer the field, what it should *not* claim, and what
would have to be true for each claim to survive review.
**Companions:** [`MISSION.md`](MISSION.md) (direction), [`ROADMAP.md`](ROADMAP.md) (state
and next steps), [`context-provisioning/FINDINGS.md`](context-provisioning/FINDINGS.md)
(evidence).

> **Prior-art caveat.** The positioning below is drawn from model knowledge to mid-2026,
> not a live literature survey. Anything here framed as "less common" should be checked
> against current work before it goes into a paper or a README.

---

## 1. The claim to stake

Not *"typed facets improve retrieval"* — that is reification, and it is old (§2). The
defensible claim is narrower and is the one the experiments actually support:

> **Vector retrieval systematically loses facet binding; metadata filtering does not
> recover it; the loss is measurable and fixable with a soft, audited join at index time
> — demonstrated on an eval designed so that facet *co-presence* and facet *binding* are
> separable.**

Four parts, each independently checkable:

| Part | Evidence today |
|---|---|
| Vector retrieval loses binding | On *"5+ years of python at a single employer"*, `baseline` ranks the correct answer 7th. |
| Metadata filtering does not recover it | `full_join` — entity graph, gate/preference join, vocabulary expansion — ranks it **unranked** and puts the binding distractor **2nd**. |
| Fixable with a soft audited join | `facet_join` ranks it **1st** (nDCG 1.000); A6 doc nDCG 0.555 → **0.966**. |
| On an eval that separates the two | `resume_kyle` (5.4y python / 3 employers), `resume_liam` (6.2y / 1 employer), `resume_jane` (6.3y tenure / 0.9y python) — identical facets, different binding, by construction. |

And the guardrail that makes it a finding rather than a general improvement: **+0.000 on
every one of A0–A5.**

## 2. What this is *not* novel against

State this plainly wherever the work is presented; a reviewer will raise it in the first
paragraph otherwise.

- **Reified n-ary relations.** `FacetBundle` is structurally a reified statement with
  qualifiers. Wikidata's statement+qualifier model, RDF reification / RDF-star, and named
  graphs all exist to stop exactly this information loss.
- **Property-graph edges with attributes.** Neo4j, Microsoft GraphRAG, LlamaIndex's
  property-graph index all extract entities *and attributed relations*. An attributed
  edge is a binding.
- **KBQA with aggregation.** "How many", "most", "at least N" over extracted structure is
  a studied problem — GrailQA, ComplexWebQuestions, WikiTableQuestions.
- **Text-to-SQL.** If the data is already relational, `GROUP BY … HAVING SUM(months) >= ?`
  is the textbook answer and the field is mature (Spider, BIRD).
- **The application domain.** Skill-duration inference is productized in HR tech; LinkedIn
  models years-of-experience-per-skill as a derived attribute, and Eightfold's pitch is a
  deep skill/experience graph.

**The honest summary: the data model is a competent re-derivation, not an invention. The
diagnosis and the measurement are the contribution.**

## 3. Candidate contributions, ranked by defensibility

**Two layers, and they carry different amounts of evidence.** Context Provisioning (§3.4)
is the meta-design — the discipline governing what enters a context window at all. The
binding work (§3.1–§3.3) is its first fully-worked instance, on one supplier. CP's
methodology is already banked and is what makes §3.2 defensible; CP's own central premise
is not yet demonstrated. Ranked below by *how much evidence exists*, which is deliberately
not the same as how interesting each is.

### 3.1 A binding-isolating benchmark — *strongest, most portable*

**What it is.** A golden set where facet co-presence and facet binding are deliberately
dissociated, so a system that conflates them scores measurably worse. Three distractor
shapes: long tenure + late technology, long technology + short tenures, and the correct
bound case. Plus the A6 compositional stratum (sum, threshold, max, before, per-group)
with derived rather than asserted answer sets.

**Why it is distinctive.** Metadata filtering is ubiquitous in vector databases and is
almost always a **flat dict per chunk** — `{tech: [python, go], employer: [PayRail, …]}`.
Filtering `tech=python AND employer=PayRail` matches a document with both *anywhere*. The
RAG-tooling world broadly treats metadata filtering as structured retrieval; these are
different, and no standard benchmark I am aware of isolates the difference.

**Shipping it.** Corpus + golden set + the derivation script, publishable independently of
any retriever. It is useful to anyone evaluating hybrid retrieval, including people who
disagree with everything else here.

**What is missing.** 18 documents. A benchmark has to survive scale, and adversarial
scale — distractors that are hard, not merely constructed. See [`ROADMAP.md`](ROADMAP.md)
§4 item 7.

### 3.2 The evaluation methodology — *most transferable*

**What it is.** Stratified buckets where every method declares where it must help **and
where it must not**, plus the granularity rule: score a hypothesis at the granularity it
is stated in.

**Why it is distinctive.** Most RAG evaluation reports pooled metrics. The must-not-help
column caught **three** measurement errors in this project's own results:

| Error | Caught by |
|---|---|
| Doc-level nDCG saturated over 14 docs at ~0.98 recall — reversed the path-prefix vs role-boost attribution | Asking why A0 moved |
| A3 confounded the role axis with the categorical axis — reversed the multi-label verdict twice | Asking why A3 disagreed with the pooled result |
| `chunk_relevance` is overlap-based, so it rewards large chunks — `flat` scores 0.721 on 71-word chunks | Asking why B0 led the ladder |

**Every metric this project added was wrong in its first form.** That is the finding worth
publishing, and it generalises past this project.

**Shipping it.** A methods write-up, or the harness itself: stratified scoring with
per-bucket must/must-not declarations, ablation groups, and the invariant tests that keep
golden data honest (span uniqueness, one-span-per-doc, per-bucket coverage).

**What is missing.** The chunk metric fix ([`ROADMAP.md`](ROADMAP.md) §4 item 1). Shipping
a methodology doc while the instrument has a known bias would be poor form.

### 3.3 `CompositionJoin` semantics — *narrow but real*

**What it is.** Composition as a **soft, unknown-aware, audited** re-rank over vector
retrieval rather than a routed hand-off to a structured system:

- `bound_with` compiles to an `EXISTS` against the **same `bundle_id`** — the binding is
  structural, not incidental.
- `per_group` aggregates within a group and takes the largest ("at a single employer").
- A document with no bundles is **unknown, not disqualified**. Composition outranks,
  never drops; every demotion carries `cause="composition"`.

**Why it is distinctive.** Not the aggregation — the *failure semantics*. Almost all
metadata filtering is hard: absence equals exclusion. That is the wrong default when
extractors are incomplete, which is always. The false negative is expensive and invisible;
the false positive is cheap and visible.

**Shipping it.** A library primitive. The natural home is
[`semrag-langchain`](../semrag-langchain), which already packages
`GatePreferenceRetriever` on the same soft/audited principle.

**What is missing.** It is a **re-ranker, not a retrieval path** — it cannot recall what
similarity never surfaced, which already cost one A6 query 0.832 instead of 1.000
([`ROADMAP.md`](ROADMAP.md) §4 item 2).

### 3.4 Context Provisioning as a discipline — *strongest premise, weakest evidence*

CP ([`context-provisioning/PREAMBLE.md`](context-provisioning/PREAMBLE.md)) is the
meta-design: the discipline of deciding what enters a model's context, in what form,
order and authority, under a budget, with a recorded reason for every admission and
exclusion. Its object is the **assembled window**, not the corpus. Everything in §3.1–§3.3
is one supplier's worth of it.

**It has already paid for itself, and that payment is banked in §3.2.** The must-not-help
column and the granularity rule are CP axes (PREAMBLE §5). They caught all three
measurement errors. Whatever happens to CP's own hypotheses, its methodology contribution
is already made.

**Where the premise is genuinely distinctive:**

| Idea | Why it is not already solved |
|---|---|
| **The provision ledger** | Agent harnesses assemble windows opaquely. Nobody can answer *"why was this file in the window and that one not?"* or *"what did compaction drop?"* Every admission carrying an attributable `cause` is an engineering contribution, and it is the prerequisite for every other CP claim. |
| **Utilization as a first-class metric** | 30% of provisions used, flat across fit — **70% dead weight** — independently corroborated by `chunk_prec` ≈ 0.10 against gold spans. The context analogue of recall@k. Almost nobody reports it, and it says most context spend is waste. |
| **Ablation applied to authored context** | *"What does this instruction file actually buy us?"* is unanswerable today because authored context has no off-switch and no metric. CP's counterfactual-replay requirement supplies both. |
| **The unification premise** | Authored instruction, retrieved documents, tool results and turn history as one class of *provision*, under one budget, one taxonomy, one audit trail. Most systems treat "the prompt" and "the retrieved context" as separate concerns with separate tooling. |

**Where it is not novel.** Several CP hypotheses restate established results and should be
cited, not claimed: **CP-H5** (layout is an independent variable) is positional-bias /
lost-in-the-middle work; **CP-H3** (authority separation) is instruction-hierarchy and
prompt-injection research; **CP-H4** (budget knee) is context-length-versus-performance
curves. CP's value there is that it *measures them in one harness with a shared guardrail*,
not that it discovered them.

**The honest weakness, and it is a serious one.** CP is measured almost entirely on the
**retrieval** supplier. The ledger has no `authored`, `tool`, `history` or `derived`
origins — a `grep` for `origin` across the joins returns nothing. So the unification
premise, which is CP's most distinctive claim, is **asserted rather than demonstrated**,
and it is demonstrated on the one supplier that needed it least. Concretely:

- **CP-H6**'s cross-origin half is untested; only same-origin redundancy was measured, and
  the answer there was no.
- **CP-H0**'s utilization number covers retrieved provisions only, and the authored share
  is exactly where dead weight is suspected to accumulate.
- **CP-H3** is unmeasurable against a 0/10 compliance floor on a synthetic probe.
- The **C6 long-horizon stratum does not exist** — no corpus is large enough for a task to
  cross a compaction boundary.

**Shipping it.** Two separable pieces, and they should not be bundled:

1. **The ledger + utilization instrument** — shippable now as a harness-agnostic recorder:
   log every span entering a window with `{origin, authority, role, tokens, provenance}`
   plus a trace-side utilization check. Useful to anyone running an agent, independent of
   every other claim here. This is the piece to build first and the piece to publish.
2. **The full discipline** — the axes, strata and hypotheses. **Not ready.** It needs
   ledger origins before its central premise is more than a framing.

**What would change the assessment.** Adding `origin` to the ledger
([`ROADMAP.md`](ROADMAP.md) §5) converts CP from a well-argued framing into a measured
claim, and it unblocks CP-H6's real half, CP-H4's eviction half, and a utilization number
that covers the whole window. It is the highest-value single item in the project.

### 3.5 Documented negative results — *undervalued*

Findings that save other people time, all measured here:

- Rhetorical spans used only as chunk **boundaries** buy nothing — `spans_no_filter` ties
  `baseline` exactly.
- A **more accurate** query classifier can make retrieval **worse**: 4.5× accuracy gain,
  −0.069 nDCG, because it answers "which roles?" on 19 of 21 queries whose answer is
  "none". Abstention is the fix, not accuracy.
- Same-origin redundancy collapse recovers **0.84%** of words — not worth building.
- Confidence gating over hand-typed constants is theatre: five literal values make any
  threshold sweep a step function.
- A single soft additive score makes facets **compete** rather than compose; the role
  boost and the categorical preference cancel.

**Shipping it.** A practitioner write-up. Cheap, honest, and the kind of thing the RAG
literature is short of.

## 4. The competitive threat to answer explicitly

The dominant industry answer to compositional queries is **agentic text-to-SQL /
text-to-Cypher**: skip the bespoke join, give the model a query tool, let it decompose. It
generalises without hand-written operator extraction and it is improving quickly.

`CompositionJoin` can justify itself — determinism, auditability, latency, cost, no schema
required, and it works over unstructured text where no table exists — but that argument is
currently **implicit and unmeasured**.

**Recommended: add an agentic-tool rung to the ladder.** Give a model the bundle store as
a query tool and let it answer A6. Then compare against `facet_join` on quality, cost,
latency and variance. That is a rung-shaped question, which is exactly what this harness
is good at, and the result is publishable whichever way it goes.

## 5. What would establish the claim

In dependency order, mapped to [`ROADMAP.md`](ROADMAP.md):

| # | Work | Which contribution it unblocks |
|---|---|---|
| 1 | Fix the chunk metric's size bias (§4.1) | 3.2 — cannot ship a methodology on a biased instrument |
| 2 | Bundle store as a candidate source (§4.2) | 3.3 — removes the re-ranker ceiling |
| 3 | Agentic-tool rung (§4 above) | 3.1, 3.3 — establishes the baseline the claim must beat |
| 4 | Corpus scale (§4.7) | 3.1 — a benchmark must survive scale |
| 5 | Isolate multi-facet binding vs multi-label-within-a-kind (§4.6) | The mission's own prediction, currently supported only indirectly |
| 6 | **Ledger origins** — `authored`, `tool`, `history`, `derived` ([`ROADMAP.md`](ROADMAP.md) §5) | 3.4 — converts CP's unification premise from a framing into a measured claim, and unblocks CP-H6's real half plus whole-window utilization. Highest-value single item in the project. |
| 7 | Counterfactual utilization (drop a provision, re-answer, diff) | 3.4 — upgrades the headline 30% from self-report to measurement |

## 6. Standing limits on any claim made from this work

- **18 documents, one domain, one embedding model, one LLM.** Budget knees, redundancy
  rates and `chunk_prec` are partly measurements of the corpus.
- **Chunk metrics are not comparable across chunkers** until §5 item 1 lands.
- **Utilization is self-reported** by the answering model, not counterfactual.
- **CP-H3 is unmeasurable** against a compliance floor of 0/10; CP-H6's cross-origin half
  and CP-H7 are untested; the C6 stratum does not exist.
- The multi-label reversal rests on **n=5** entity-free A3 queries.

None of these blocks the §1 claim. All of them bound it, and each should appear beside any
number this project publishes.
