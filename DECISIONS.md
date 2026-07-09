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
