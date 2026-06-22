# Semantic-Tagged RAG Pipeline — Evaluation Design v0.1

> **Companion to** `semantic-rag-handoff.md` and `semantic-rag-architecture-draft.md`.
> **Purpose:** define an evaluation that isolates *this design's* contribution rather than re-proving that structure beats flat chunking.
> **Resolves** open question #6 in the handoff ("does role-aware retrieval beat a plain semantic baseline?") — and corrects its framing.

---

## 1. The framing trap to avoid

Discourse-aware retrieval is established prior art (DISRetrieval, Disco-RAG, 2025–2026). The key empirical fact from that work: a principled structure beats flat chunking by a **modest** margin (~1–4 points on standard QA), and a discourse tree beats a balanced-binary tree of the same machinery — but not by a lot.

Implication: **"we beat plain semantic RAG" proves almost nothing.** A single RST tree already clears that bar. The evaluation must isolate whether this design's *added* complexity (overlapping multi-label spans, role-keyed multi-vectors, role-as-filter) earns its keep *beyond a single-tree baseline*.

The differentiator is **role-as-query-time-filter**, a capability the prior art does not have and does not measure. Its benefit only appears on **role-targeted queries**. Standard QA benchmarks contain none of those, so on QASPER/QuALITY this design may tie the simpler tree and look like wasted complexity. **If we don't build a role-targeted eval set, the central claim is unmeasurable.**

---

## 2. Prior-art reference points (what we're measuring against)

- **DISRetrieval** — single sentence-level RST tree; bottom-up LLM-enhanced internal nodes; one embedding per node; retrieval scores query against all nodes and does dual selection (direct leaves + subtree expansion of relevant internal nodes). Structure picks granularity; it never filters *by* role. This is the real prior-art baseline (B2 below).
- **Disco-RAG** — intra-chunk RST trees + inter-chunk rhetorical graph folded into a generation planning blueprint. Generation-side, less directly comparable; treat as related work, not a retrieval baseline.

Two findings to carry into our design:
1. Parser/annotator quality bounds the whole system (→ ties to our confidence-calibration open item).
2. The LLM used for node enhancement barely affects results (<0.5%) → don't over-invest in the enhancement model; invest in the annotator.

---

## 3. The baseline ladder

Each rung isolates one claimed contribution. Hold **retrieved-context length fixed** across all rungs (this is how the prior art ensures fair comparison).

| ID | System | Isolates |
|----|--------|----------|
| **B0** | Flat semantic chunking (plain RAG) | floor; not the real baseline |
| **B1** | Structural-aware chunking only (structural axis) | value of free structure |
| **B2** | Single discourse-tree retrieval (DISRetrieval-style) | **the real prior-art baseline** |
| **B3** | Standoff multi-label spans used for boundaries/organization only (no role filtering) | does overlapping multi-label beat a single tree for *organization*? |
| **B4** | Full design: role-as-filter + multi-vector-per-role + path-prefix | does the queryable-role capability add what B2/B3 cannot? |

Then run the categorical/graph axis as an independent toggle (on/off) across the rungs to measure its separate contribution.

### Expected result (state the hypothesis up front)
- **B3 ≈ B2** (marginal). If the win came from "structure beats flat," a single tree captures most of it and the multi-label machinery is *not* justified on organization grounds alone.
- **B4 > all** *only on role-targeted queries*. This is where the design lives or dies.

If B4 does not beat B2 on role-targeted queries, the design's complexity is not justified — that is the decision this eval exists to make.

---

## 4. Datasets

### 4.1 Organization quality (rungs B0–B3)
Reuse public long-doc QA benchmarks, scored against gold evidence:
- **QASPER** — research papers; relatively independent sentences.
- **QuALITY** — long-form reading comprehension (multiple choice).
- **NarrativeQA** — book-length narratives; stress test for very long docs.

These measure whether our chunking/organization is competitive. They will **not** surface the B4 differentiator.

### 4.2 Role-targeted queries (rung B4) — must be custom-built, stratified by axis-alignment

No public benchmark tests "retrieve by rhetorical/categorical role." Build a domain set (resume domain as primary target). Each query needs gold annotations of which spans satisfy it, **including the role**, so retrieval is scored on role precision, not just topical relevance.

**Critical: stratify by axis-alignment, not by "complexity."** The mechanism behind multi-vector is *reduced semantic dilution* — giving each role its own sharp vector instead of a blurry centroid of all roles in a chunk — **not** "carries more nuance." So the gain does not scale with query difficulty in general; it scales with how much the query's information need projects onto the axes the index is decomposed by. "Complex" is a leaky, confounded proxy (complex queries are *likelier* to be axis-aligned, but multi-hop/relational complexity gets zero benefit from multi-vector — that's Pipeline B's job). A simple single-role query can out-benefit a complex multi-hop one. Stratifying by complexity will smear the effect; the no-benefit complex queries dilute the measured gain and make the design look like it underperforms when it's just being measured on the wrong queries.

Define the strata along two dimensions — **role-cardinality** (how many roles the need spans) × **axis-coverage** (which indexed axes the need touches):

| Bucket | Description | Predicted B4 vs. B2 |
|---|---|---|
| **A0 — unaligned** | need touches no indexed role/category (lexically hard or single-faceted, e.g. "summarize this résumé") | neutral to slightly **negative** (extra vectors crowd top-k) |
| **A1 — single-role, rhetorical** | one rhetorical role, e.g. "find the **caveats** about X" | small-to-moderate gain (target span isn't diluted in a single chunk) |
| **A2 — single-axis, categorical** | one categorical facet, e.g. "**fintech**-domain experience" | gain mostly from Pipeline B filtering, not multi-vector |
| **A3 — multi-role, same chunk** | several roles co-located in one chunk, e.g. "Python **evidenced by shipped work**, not just listed" | **largest gain** — this is exactly the dilution case multi-vector fixes |
| **A4 — mixed-axis** | rhetorical role + categorical filter, e.g. "**evidence** of distributed-systems resilience in a **payments** context" | gain if both axes classified correctly; sensitive to the query classifier |
| **A5 — multi-hop / relational** | requires traversing entity relationships, e.g. "who worked **with** whom on X" | ~zero from multi-vector; graph-traversal (Pipeline B) territory |

Aim for roughly balanced counts per bucket so the effect is visible per-stratum rather than averaged away. **A3 is the make-or-break bucket** — it's the cleanest test of the multi-vector claim. **A0/A5 are the guardrail buckets** — they should confirm the predicted neutral/negative, and if A0 shows large *gains* something is mislabeled.

Because every bucket's outcome is conditional on the query-side classifier projecting the query onto the right axes, **log the classifier's axis decomposition per query** and score it separately — a B4 miss caused by misclassification is a different failure (and fix) than a miss caused by the index decomposition itself.

---

## 5. Metrics

| Concern | Metric |
|---|---|
| Retrieval (vs gold evidence) | token-level F1, Recall |
| Role-targeted retrieval (B4) | role-precision / role-recall (did we retrieve spans of the *requested* role?) |
| Query classifier (B4) | axis-decomposition accuracy, logged per query and scored separately from retrieval |
| Downstream answer quality | F1-Match (QASPER), accuracy (QuALITY), BLEU/ROUGE/METEOR (NarrativeQA), domain rubric for resume queries |
| Cost asymmetry (domain-specific) | false-negative rate on qualified-candidate retrieval, tracked separately |

**Report every B4 metric per axis-alignment bucket (A0–A5), never pooled.** A pooled B4 number is the trap from §4.2: A0/A5 (no expected benefit) average against A3 (largest benefit) and hide the effect. The decision in §7 is made per-stratum.

Note: the prior art does **not** evaluate role-targeted retrieval or the false-negative cost asymmetry. Both are ours to define and own; §3's decision hinges on the first, and the hiring use case hinges on the second.

---

## 6. Ablations worth running

1. **Standoff multi-label vs. forced single-parent** — directly tests the core data-model claim (can one span hold two simultaneous roles usefully?).
2. **Path-prefix on/off** — isolates the generalized-contextual-retrieval contribution.
3. **Annotator confidence gating on/off** — ties to calibration; measures the unknown-vs-absent filtering benefit.
4. **Annotator quality sweep** — since prior art shows parser quality bounds performance, sweep annotator quality and confirm the same dependency (and where it plateaus).
5. **Categorical axis: hard-gate vs. soft-signal vs. hybrid** — validates the gate/preference join decision under the false-negative asymmetry.

---

## 7. Decision criteria (what the eval must answer)

1. Does **B4 beat B2 on the axis-aligned strata (esp. A3, the multi-role same-chunk case)** by a margin that justifies the added complexity, while staying neutral-to-acceptable on A0/A5? (Primary go/no-go — judged per-stratum, never on pooled B4.)
2. Does the **categorical axis** add measurable value over the rhetorical-only system on mixed queries?
3. Does **confidence-gated, unknown-aware filtering** reduce false negatives vs. naive hard filtering without tanking precision?
4. Is the **annotator** (not the enhancement LLM) the binding constraint, as prior art predicts? If so, that's where to invest.

If #1 is negative, fall back to B2 (a single discourse tree) and drop the multi-label/multi-vector machinery — it would be cheaper and roughly as good.
