# Semantic-Tagged RAG Pipeline — Architecture Draft v0.1

> Status: first draft for iteration. Open questions flagged inline with **[Q]**.

## 1. Design principles

1. **Immutable source.** Raw document text is stored once and never mutated. Everything else is a layer of references (offsets) over it.
2. **Standoff annotation, not inline markup.** Semantics are emitted as separate `{start, end, ...}` spans, never injected as inline tags. Nesting and overlap become trivial because spans are just intervals over the same text.
3. **Three orthogonal axes.** Every span answers an independent question:
   - **Structural** — *what element is it?* (Title, Section, ListItem, Table, CodeBlock). Parser-derived, no model.
   - **Rhetorical** — *what is it doing?* (Definition, Caveat, ProceduralStep, Claim, Evidence). Small-model classification; this is the axis that genuinely nests by communicative scope.
   - **Categorical** — *what is it about?* (Employer, Domain, TechStack). Entity recognition + linking; nests by attribution/provenance.
4. **Two pipelines, joined at query time.** Fuzzy semantic retrieval and hard structured filtering have different data structures and shouldn't be forced through one chunker.
5. **Roles must be exploited at retrieval** or none of the ingestion machinery is justified. Query-side classification into the same taxonomy is mandatory, not optional.

## 2. Shared substrate

**Document Store** holds the canonical record:

```
Document {
  doc_id
  source_text            # immutable
  doc_type               # selects taxonomy maps
  structural_skeleton    # list of typed elements w/ offsets (from parser)
}
```

All offsets in every downstream layer reference `source_text`. Both pipelines read this; neither rewrites it.

## 3. Stage 1 — Taxonomy

Closed at the **dimension** level; the **value** level differs by axis.

| Axis | Dimensions closed? | Values closed? | Mechanism |
|---|---|---|---|
| Structural | yes | yes | rule/parser |
| Rhetorical | yes | yes (fixed label set) | span classifier |
| Categorical | yes | **no** (open, growing) | NER + entity linking |

- `doc_type → rhetorical_tagset` map and `doc_type → categorical_dimensions` map are predefined.
- **[Q]** Do we allow a user-provided tagset to override the map, and if so do we validate it against a schema or accept free-form?

## 4. Pipeline A — Semantic / retrieval path

```
source_text
  └─> [A1] Structural parse        (Unstructured.io / Docling)
        └─> structural skeleton + offsets
  └─> [A2] Rhetorical annotation   (small model, section-scoped)
        └─> standoff spans
  └─> [A3] Role-aware chunker       (custom; SemanticChunker/Chonkie for base boundaries)
        └─> chunks (text stored once) + role assignments
  └─> [A4] Path-prefixed embedding  (embedding model)
        └─> one vector per (chunk × role)
  └─> Vector Store                  (Qdrant / Weaviate / LanceDB)
```

**[A2] Annotation contract** — model emits standoff spans over the structural frame, one section at a time:

```
Span {
  doc_id
  span_id
  axis: "rhetorical"
  start, end            # offsets into source_text
  tag                   # from closed rhetorical set
  confidence            # 0..1
  parent_id             # nesting by scope; null at top
}
```

**[A3] Chunker** — resolves the flatten-vs-tree dilemma via the third option:
- Text payload stored **once**, addressed by `chunk_id`.
- Tree/graph captures structural + rhetorical lineage.
- Only **vectors** multiply by role, not text.
- Root-to-node path is materialized as the **context prefix** for embedding.

```
Chunk {
  chunk_id
  doc_id
  text_ref: {start, end}        # references source_text, not a copy
  structural_path: [...]        # e.g. [Section#2, ListItem#4]
  rhetorical_roles: [tag, ...]  # may be multiple (overlap)
  parent_chunk_id
}
```

**[A4] Embedding** — render the semantic path into the embedding *and* keep raw tags as filterable metadata:

```
Vector {
  vector_id
  chunk_id
  role                  # the (chunk × role) key
  context_prefix        # "Section: X > Step: Y > Caveat:" derived from path
  embedding
  metadata { doc_id, tags, structural_path }
}
```

This is the Anthropic contextual-retrieval idea generalized from "document context" to "semantic path." Dedup at synthesis is by `chunk_id`.

## 5. Pipeline B — Categorical / structured path

```
source_text
  └─> [B1] Entity extraction        (NER, dimension-scoped)
        └─> raw mentions + offsets + confidence
  └─> [B2] Linking / normalization  (resolve aliases → canonical entity)
        └─> canonical entities
  └─> [B3] Graph assembly
        └─> property graph
  └─> Graph Store                   (Neo4j / Memgraph / property graph)
```

Entities stored **once, canonicalized**; relationships are edges (this dissolves "Python used at three employers" — one node, three edges):

```
Entity {
  entity_id
  canonical_name
  type            # Employer | Domain | TechStack
  aliases: [...]
  confidence
}

# Edges carry the provenance/quantitative payload
(Candidate)-[USED {years, recency, source_span}]->(TechStack)
(TechStack)-[APPLIED_AT]->(Employer)
(Candidate)-[WORKED_IN {years}]->(Domain)
```

- **[Q]** Canonical root of the graph: skill-rooted or employer-rooted? Edges make this mostly moot, but the default traversal entry point still needs picking.
- **[Q]** Entity linking target: a controlled vocabulary we maintain, or an external KB? Affects normalization recall for long-tail tech names.

## 6. Query path — the join

```
query
  └─> [Q1] Query understanding
        └─> decompose into typed constraints + free semantic intent
  └─> [Q2] Constraint typing
        └─> each constraint => GATE or PREFERENCE
  └─> [Q3a] Graph filter (GATEs, hard, confidence-gated, unknown-aware)
  └─> [Q3b] Vector search (semantic intent + PREFERENCEs as soft signal)
  └─> [Q4] Fusion / rerank
        └─> ranked candidates w/ explanations
```

**[Q2] Constraint typing** is the central decision. Per the analysis:

```
QueryConstraint {
  raw
  axis                    # categorical | rhetorical
  value
  kind: "gate" | "preference"
  weight                  # for preferences
  confidence_threshold    # for gates: only hard-filter above this
}
```

Routing rules:
- **Gate** (work auth, clearance, hard location): hard graph filter. But filter on **known-presence**, never on absence — `absent`/`low-confidence` is treated as **unknown**, not excluded.
- **Preference** (tech, domain, seniority): soft term in the scoring function.
- **Fuzzy categorical match**: gates and preferences both match via ontology/embedding expansion over the entity space, so "fintech" hits "payments/banking/trading" and an unnormalized value degrades to a near-miss rather than a silent zero.
- **Relaxation ladder**: if the gated set falls below *k*, relax in predefined priority order.

**Scoring (preferences + semantic):**
```
score = α·semantic_sim
      + β·Σ(preference_match · weight)
      + γ·quantitative_fit(years, recency)
```
- **[Q]** Tune α/β/γ empirically; expose as config.

**Design rationale — error asymmetry:** in recruiting a false negative (dropping a qualified candidate) is costly and invisible; a false positive is cheap (human review). This biases the whole join toward soft-over-hard on *extracted* entities, reserving hard gates for high-confidence, non-negotiable facts. It also argues for keeping exclusions **auditable** (every drop carries a reason).

## 7. Component / tooling map

| Stage | Primitive(s) |
|---|---|
| A1 structural | Unstructured.io, Docling |
| A2 rhetorical annotation | small LLM; LlamaIndex metadata extractors (adapted to run pre-chunk, section-scoped) |
| A3 base boundaries | LangChain SemanticChunker, Chonkie — as input to custom chunker; spans act as hard boundary constraints |
| A4 / vector store | embedding model + Qdrant / Weaviate / LanceDB (multi-vector-per-payload + metadata filter) |
| B1/B2 entity | NER + entity linking against controlled vocab |
| B3 / graph store | Neo4j / Memgraph |
| Q4 fusion | reciprocal-rank-fusion or weighted; custom reranker |

## 8. Open questions to resolve next iteration

1. **[Q-tagset]** User-provided taxonomy override: validated schema vs free-form?
2. **[Q-graph-root]** Default graph traversal entry point.
3. **[Q-linking]** Controlled vocab vs external KB for entity linking.
4. **[Q-weights]** α/β/γ tuning methodology and eval set.
5. **[Q-confidence]** Calibration of extractor confidence so the gate threshold is meaningful.
6. **[Q-eval]** End-to-end eval: how do we measure that role-aware retrieval beats a plain semantic baseline? (If it doesn't, Pipeline A's complexity isn't earning its keep.)
