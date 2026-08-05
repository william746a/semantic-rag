# semantic-rag Decisions

Load-bearing decisions for the semantic-tagged RAG testbed. These are settled and
transcribed from `semantic-rag-handoff.md` (sections 3-4). Each is paired, where
practical, with a guardrail test in `tests/test_guardrails.py` so the scaffold
cannot silently drift back into a rejected design.

The reasoning is recorded deliberately: the reasoning is what protects the decision.

## 0001: Standoff annotation only, never inline markup

Status: accepted (handoff decision 1)

Semantics are emitted as separate `{start, end, tag, confidence, parent_id}` spans
over immutable source text, never injected as inline `<caveat>...</caveat>` tags.

Why: small models drop closing tags and mangle wrapped text; inline nesting is
ambiguous. Spans-as-intervals make overlap and nesting trivial, which is the exact
property this project needs. This is the single decision that makes the nesting
problem tractable.

Guardrail: `Span` carries offsets, not text; the source text is never modified by
annotation. `test_annotation_is_standoff`.

## 0002: Source text is immutable and stored once

Status: accepted (handoff decision 2)

`Document.source_text` is frozen. Every downstream layer is a layer of offset
references. No stage rewrites the source.

Guardrail: `Document` is a frozen Pydantic model; `test_source_text_immutable`.

## 0003: Store chunk text once; multiply only vectors by role

Status: accepted (handoff decision 3)

Rejected both "flatten + duplicate text" and "pure tree." The chosen third option:
one canonical chunk payload addressed by `chunk_id` (referenced by offsets, not a
copy), a tree/graph for lineage, and one vector per `(chunk x role)`.

Why: gets duplication's simple retrieval without storing text N times; dedup at
synthesis is just by `chunk_id`.

Guardrail: `Chunk` has a `text_ref`, no `text` field; `test_chunk_stores_no_text`.

## 0004: Embed the semantic path as a context prefix

Status: accepted (handoff decision 4)

The root-to-node path (e.g. `Section > ProceduralStep > Caveat`) is rendered into a
prefix before embedding each role-vector, so a nested span is embedded aware of its
lineage. Generalizes Anthropic contextual-retrieval from "document context" to
"semantic path."

## 0005: Two pipelines that join at query time, not one mega-chunker

Status: accepted (handoff decision 5)

- Pipeline A (semantic/retrieval): structural parse -> rhetorical standoff
  annotation -> role-aware chunker -> path-prefixed multi-vector embedding ->
  vector store.
- Pipeline B (categorical/structured): entity extraction -> linking/normalization
  -> property graph.

They share only the immutable source text + offsets. Pipeline B is stubbed in the
first slice but its seams are reserved.

## 0006: Categorical entities stored once, canonicalized, relationships as edges

Status: accepted (handoff decision 6)

"Python used at three employers" = one node, three edges. Implemented: entities are
upserted once into `SQLiteGraphStore` (keyed by canonical name + type) and every
doc's usage is a mention edge with standoff offsets + confidence.

Guardrail: `test_vocab_extractor_entities_once_mentions_as_edges`.

## 0007: Query-side classification into the same taxonomy is mandatory

Status: accepted (handoff decision 7)

None of the ingestion machinery is justified unless retrieval exploits the roles.
The query is decomposed into the same axes. The first slice ships a heuristic
query-side role classifier so the role_aware experiment genuinely exploits roles at
retrieval rather than only embedding them passively. Highest-risk component.

## 0008: Query join = constraint typing (gate vs preference), never a uniform filter

Status: accepted (handoff decision 8 / section 5)

Each query constraint is a gate (hard filter, on known-presence above a confidence
threshold, never on absence) or a preference (soft scoring term). Biased
soft-over-hard because dropping a qualified candidate is the expensive, invisible
error. Every exclusion stays auditable.

Implemented in `GatePreferenceJoin`: gates stratify by known-presence (unknown docs
are only ever outranked, with an audit reason, never filtered); a relaxation ladder
softens gates to preferences when the known-present set cannot fill k; preferences
add a soft beta-weighted term; both match through the controlled vocabulary's fuzzy
expansion. The harness tracks relevant-doc drops separately (`rel_drops`) per the
false-negative cost asymmetry.

Guardrails: `test_join_gate_prioritizes_known_presence_never_drops_silently`,
`test_join_relaxation_ladder_when_gated_set_below_k`.

## 0009: Annotation is multi-label; roles may be demonstrated, not only declared

Status: accepted (2026-07-26)

Every matching annotation rule emits its own leaf-width span, so a passage that plays
several roles produces several overlapping spans and the chunk carries all of them.
`HeuristicAnnotator(multi_label=False)` restores the previous argmax behaviour as the
`role_single_label` ablation rung. The LLM annotator returns a `tags` list on the same
contract (legacy single-`tag` replies still parse, so the completion cache survives).

A domain may also declare `mention_role` + `mention_dimension`. A passage naming a known
entity of that dimension then carries that rhetorical role even with no declarative
phrasing: "led the sharded Postgres migration, cutting p99 by 42%" is Evidence by rule
and Skill by mention. `role_no_mentions` ablates it.

Why: the annotator previously returned a single argmax tag per structural leaf, so **no
chunk in any corpus ever carried more than one role**. Multi-vector-per-role emitted
exactly one vector per chunk, the A3 "multi-role same chunk" bucket contained no
multi-role chunks, and the `role_single` ablation could not differ from `role_aware`.
The project's central data-model claim was unexercised rather than unsupported. Separately,
the `Skill` rules matched only declarative language ("proficient in ..."), which in the
recruiting corpus lives in a different section from the accomplishments — so Skill and
Evidence could never co-occur even once multi-label was fixed.

Spans deliberately **overlap rather than tile**. `RoleAwareChunker` splits leaves at span
boundaries, so sub-leaf tiling spans would produce more *single*-role chunks — the
opposite of the intent. Nesting by communicative scope (`Span.parent_id`) remains the
richer future option.

This does not reintroduce the rejected "categorical as a third annotation layer": entity
mentions are *evidence for a closed rhetorical tag*, never rhetorical tags themselves, and
Pipeline B remains the only home for categorical values.

Guardrails: `test_annotator_is_multi_label`,
`test_multi_label_annotation_yields_multi_role_chunks`, `test_mention_role_marks_demonstrated_skill`.
The harness reports `mean_roles_per_chunk` and `multi_role_chunk_share` so a run cannot
silently claim the multi-vector design while emitting one vector per chunk.

**Measured outcome (2026-07-26, same day).** The machinery works — `multi_role_chunk_share`
0.155, 119 vectors over 103 chunks — and the hypothesis it enables is **negative on this
corpus**: `role_single_label` scores 0.4875 chunk_ndcg against multi-label's 0.4552, and
0.4374 vs 0.3889 on A3. More roles per chunk means the role boost discriminates less
(role *inflation*, the mirror of role dilution). Role precision moves the other way
(0.658 → 0.727), which is why the doc-level and role-level metrics disagree with the
chunk-level one. `semrag ablate multilabel` reproduces this. The decision stands as
machinery — without it the question was unanswerable and `role_single` was a no-op — but
`multi_label=False` is the better default until a corpus is found where co-location pays.

## 0010: Relevance is scored at chunk level as well as doc level

Status: accepted (2026-07-26)

`relevant_texts` gold spans are resolved to offsets at scoring time and the ranked chunks
are scored against them directly: `chunk_ndcg`, `chunk_recall`, `chunk_precision`, per
query and per bucket.

Why: A3 asks whether the roles a query needs are **co-located in one retrieval unit**.
Doc-level nDCG over a deduplicated doc-id list answers a different question, and on a
14-document corpus at ~0.98 recall it is close to saturated — so a better index cannot
move it and the bucket could not demonstrate its own hypothesis. Doc-level metrics are
kept (they are stable across runs, since chunk ids are random per run); the chunk-level
ones are what the role hypotheses are actually stated in.

A gold text that no longer matches its document is logged as `gold_span_not_found` and
skipped, so corpus drift surfaces as a data error rather than a silent miss.

Guardrails: `test_chunk_relevance_flags_overlap_only_within_the_same_doc`,
`test_chunk_ndcg_rewards_ranking_gold_chunks_first`,
`test_chunk_recall_counts_gold_spans_covered`, `test_chunk_precision_is_the_dead_weight_metric`.

## 0011: Facets bind into episodes; composition is a join over bundles

Status: accepted (2026-07-26)

`FacetBundle` is a standoff span carrying several `(dimension, value)` facets plus the
quantity that span measures (`months`, `start_month`, `end_month`). One experience bullet
is one bundle, because that is the span over which a duration, an employer, a domain and
a set of technologies genuinely co-refer. `BundleExtractor` emits them; `bundles` and
`bundle_facets` store them; `months_per_doc` / `earliest_use` aggregate over them.
`QueryConstraint` gains `op`, `months`, `before_month`, `per_group` and `bound_with`;
`CompositionJoin` resolves them, wrapped around `GatePreferenceJoin`. The `facet_join`
rung is the off-switch.

Why: `EntityMention` records that a document mentions Python somewhere and PayRail
somewhere. That is co-presence, and it cannot distinguish five years *of Python* from
five years at an employer where Python was touched once. This is the "quantitative
payload" 0006 promised and never shipped, and without it the project's founding example
— *"5 years of Python at Employer X"* — was unrepresentable (MISSION §4).

`bound_with` is the load-bearing part: each bound facet becomes an `EXISTS` against the
**same** `bundle_id`, so "python at a fintech employer" is a property of one episode
rather than two independent document-level facts. `per_group` aggregates within a group
and takes the largest, which is what "at a single employer" means.

Soft over hard survives (0008): composition **outranks**, never drops. A document with no
bundles is unknown, not disqualified — an extractor that missed a date must not silently
delete a candidate. Every demotion carries `cause="composition"`.

Measured on the A6 stratum: doc nDCG **0.555 → 0.966**, recall 0.700 → 0.950, and every
other bucket moved by **+0.000**. On the binding query the correct answer went from
unranked to rank 1 while the distractor that shares its facets but not its binding was
demoted.

Guardrails: `tests/test_facets.py` — binding to one span, `per_group` separating equal
totals, `bound_with` requiring the same bundle, operator parsing, never-drop-on-absence,
and inertness when a query asks for no aggregation.

## 0012: Chunk relevance is graded by coverage, not binary on overlap

Status: accepted (2026-08-02). Amends 0010, which stands otherwise.

`chunk_relevance` returns a gain in [0, 1] — the share of the retrieved chunk that is gold
evidence, unioned over the gold spans it contains — and `chunk_ndcg` uses those gains
directly (linear, so the binary case reduces exactly to the old numbers). `chunk_recall`
requires a gold span to be covered to at least `chunk_min_coverage` (default 0.5), unioned
across the top-k so a boundary falling mid-evidence does not lose the span twice.
`chunk_precision` becomes the mean gain, which is what "the dead-weight metric" always
meant. Off-switch: `SEMRAG_CHUNK_METRIC=overlap` (or `--chunk-metric overlap`) restores
0010's binary form, and both are reported side by side.

Why: 0010's metric marked a chunk relevant on **any** overlap, so it paid for chunk size.
`flat` (B0, 71.4-word chunks) out-scored every structured rung (12.4-word chunks) while
losing to them at document level — an artifact that blocked every cross-chunker claim
(FINDINGS §0.5). This is the third instrument defect the must-not-help discipline has
caught, after doc-level saturation (§0) and A3 confounding (§0.2).

Shares are computed over characters, not words: offsets are the only ground truth at the
metric layer, and for a ratio over the same prose the two agree closely. Overlapping gold
spans are merged before summing, because 0009 has spans deliberately overlap rather than
tile, and a naive sum would push a gain above 1.0.

**Absolute chunk numbers drop across the board** and are not comparable to any figure
published before 2026-08-02: a 12-word chunk holding a 6-word gold span now scores 0.5,
not 1.0. What the numbers mean has changed; what they rank has not.

Guardrails: `test_a_large_chunk_no_longer_earns_a_small_chunks_credit` (the defect, as an
assertion), `test_graded_ndcg_reduces_to_the_binary_metric_when_chunks_match_gold`,
`test_overlapping_gold_spans_do_not_double_count`,
`test_recall_requires_a_minimum_share_of_the_gold_span`,
`test_recall_unions_coverage_across_chunks`,
`test_coverage_grading_removes_the_chunk_size_premium` (end-to-end on the corpus), and
`test_within_chunker_ordering_survives_the_metric_change` (the must-not-help column).

## 0013: Quality is scored at answer level, and every comparison carries an interval

Status: accepted (2026-08-02)

Two instruments, both new, both offline:

`semrag answers` scores an **answer** against the golden set's gold spans —
`evidence_recall`, the share of gold evidence spans whose content reached the answer —
across a budget curve for ONE system. The default answerer is extractive (the window is
the answer), which needs no API key and measures the **ceiling**: evidence available per
token, the best any downstream model could do with what it was handed. `--llm` swaps in a
real answerer, and the gap between the two is the model's contribution.

`semrag compare --ci` puts a paired bootstrap interval on every rung-to-rung delta,
pooled and per bucket.

Why: the project's token-efficiency claim ("the same quality on ~30% of the tokens") was a
claim about output supported entirely by retrieval metrics, one of which (doc-level nDCG)
the corrections log had already discredited — and no comparison anywhere in the repo
carried an interval, on a 57-query set where a 0.03 difference is roughly one query
changing its mind. Both gaps produced a concrete correction the day the instruments
existed: 30% is on the wrong side of the interval (parity is at ~42%), and a headline A1
result from earlier the same day did not survive its own interval at n=7. See
FINDINGS §0.7.

Recall is the headline and precision against gold spans deliberately is not: gold spans
are minimal proof, not model answers, so an answer that adds a sentence of context is not
wrong (the minimal-proof policy, FINDINGS §0.1).

Reporting rule, and the reason for the "% of ceiling" column: an interval containing zero
means *no detectable difference*, never *no difference*. An equivalence claim needs a
pre-specified margin and an interval inside it — at n=53 the half-width is 0.099, so no
margin worth claiming is currently reachable, and that is a query-count problem rather
than a policy problem.

Guardrails: `tests/test_stats.py` (identical runs give a zero interval, a constant offset
excludes zero, a small shift with large scatter does not, pairing is by query text and
drops incomplete pairs, seeds are reproducible), `tests/test_answer.py` (paraphrase counts
and omission never does, stopwords alone cannot deliver a span, a longer answer is not
penalised, the budget caps the window, evidence recall is monotone in budget, and the
extractive run renders the word CEILING).

## 0014: Authored context is a provision like any other, and compliance is a metric

Status: accepted (2026-08-05). Extends 0013.

`semrag.provisioning` carries the PREAMBLE §3 provision record with `origin`, `authority`,
`stability` and `governs`. Authored context lives in `data/authored/<domain>.md` with
standoff annotations in a sidecar `.yaml`, addressed by anchor rather than rewritten
(0001). Three budget policies: `partitioned` (authored reserved), `unified` (one budget,
authored evictable), `typed` (authored admitted by fit to the need).

`semrag.eval.compliance` scores whether an answer obeyed the instructions — three
deterministic checks and a judge for the two that regexes cannot see. A check returns
`None` where it does not apply; an inapplicable check is never a pass, or the rate measures
which checks were written.

Why: authored context adds no facts, so `evidence_recall` measures its cost exactly and its
benefit not at all — which is why FINDINGS §0.8's `unified` condition converged on "delete
the instruction file". Without a behavioural metric the unification premise is not merely
untested, it is undecidable.

**The claim is stated so it can fail** (`semrag.eval.unification`, and the pre-registration
in `context-provisioning/UNIFICATION-RUNBOOK.md`). It is not "share a budget" — that is
arithmetic. It is that the right authored context *varies by need*, so `typed` must beat
both constants. Two falsifiers: no compliance effect (per-block counterfactual), or
need-independence (`need_dependence`, already **0.58** on structure alone, so that half
survives without a model).

**Positive controls are part of the instrument.** `block_value` is validated against a stub
that complies exactly when the governing block is present; it reports +1.000 [+1.000,
+1.000] for those blocks and a flat zero for one nothing exercises. Building the control
caught a bug in the control itself — an earlier stub branched on window content in a fixed
order and reported three blocks as worthless — which on a live model would have read as a
finding. An instrument nobody has shown can see the phenomenon is how three conclusions
went wrong here already.

A block that governs nothing in the need set is reported **UNTESTED**, never as zero value:
"we did not test it" and "we tested it and it bought nothing" must not look the same.

Guardrails: `tests/test_unification.py` (checks fire on the right needs and abstain
elsewhere, the judge is scored against labels before it is believed and its prompt never
names the condition, typed admission keeps only what the need requires and is not a
disguised budget cut, typed selection varies by need, the counterfactual detects a block
that pays and reports a redundant one as worthless), `tests/test_provisioning.py`.

## Rejected alternatives (do not reintroduce)

- Inline HTML-style tags injected by the model (see 0001).
- Open-ended taxonomy: rhetorical dimensions and values stay closed per `doc_type`;
  only categorical values are open.
- Treating categorical as a third annotation layer feeding the same chunker; it is a
  parallel structured-extraction path (Pipeline B).
- Flatten-and-duplicate text, or pure-tree-only (see 0003).
- Uniform hard pre-filtering on all categorical constraints.
- Hard-filtering on the absence of an entity. Absence / low-confidence = unknown,
  never excluded.

## Testbed decisions

## T001: Eval-first thin slice

Status: accepted

The decisive open question (handoff 8.6) is whether role-aware retrieval beats a
plain semantic baseline. The scaffold is built so a new concept is just another
stage implementation wired into a named experiment, judged by the same harness over
a shared corpus + golden set.

## T002: Swappable stores; simplest local backend first

Status: accepted

Every stage and store is a Protocol. A numpy in-process vector store ships first;
Qdrant/Neo4j are pluggable placeholders behind the same interfaces.

## T003: Local sentence-transformers embeddings, hashing fallback for tests

Status: accepted

Default embedding backend is local sentence-transformers (all-MiniLM-L6-v2). A
deterministic hashing embedder is the offline/CI fallback so tests and a first
end-to-end run need no model download.

## T004: LLM stages are cache-backed drop-ins behind existing protocols

Status: accepted (2026-07-09)

LLM-backed stages (annotator, query classifier, entity extraction, judge) run via
OpenRouter (default model `anthropic/claude-haiku-4.5`, `SEMRAG_LLM_MODEL`) behind the
same stage protocols as the heuristics, which remain as offline fallbacks and ablation
rungs. Every completion is disk-cached by (model, system, prompt) hash in
`.llm-cache/` so eval runs are reproducible and re-runs are free. The LLM never emits
offsets or rewrites text: annotators send numbered structural elements and receive
only per-index tag assignments, so annotation stays standoff by construction
(guardrail: `test_llm_annotator_is_standoff_and_closed_set`). Tests use fake/scripted
clients; no test touches the network. Embeddings stay local (T003): OpenRouter has no
embedding endpoint.

## T005: Temporal RAG integrates as stages + experiments, sharing the graph seam

Status: accepted (2026-07-09)

`temporal_rag_design.md` is a complementary design, not a revision: it lands as new
stage implementations (Temporalizer, EdgeBuilder, TemporalIndex, TemporalRetriever)
wired into named experiments (`temporal_min` = design Phase 1, `temporal_full` /
`temporal_full_llm` = all four retrieval stages), judged by the same harness (T001).
Its relationship graph shares the Pipeline B SQLite store (0006): chunk-to-chunk
sequential/topical edges live next to entity mention edges, and topical edges use
Pipeline B's entity extraction for overlap and topic filters. TemporalMeta is
optional on Chunk - documents without timestamps degrade gracefully (design
section 10). Chronological coherence is scored with Kendall's tau on `chronological`
golden queries and duplicate collapse with a redundancy rate over annotated
`duplicate_clusters`; both surface in the report next to the rank metrics. Known
trade-off, recorded deliberately: chronological reordering (stage 4) lowers MRR/nDCG
by construction on evolution queries - tau is the right order metric there, and the
rank metrics are kept for the non-chronological queries. Cross-doc `precedes` edges
are not materialized; the temporal index serves stage-2 range expansion.
