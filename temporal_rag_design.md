# Temporally-Aware, Diversity-Conscious RAG
### Design Document v0.1

> **Status:** Draft for iteration
> **Audience:** Local coding agent + human reviewer
> **Goal:** Provide enough structure to begin prototyping while leaving implementation details open for refinement.

---

## 1. Problem Statement

Standard RAG pipelines treat retrieval as a flat similarity-ranked lookup over independently embedded chunks. This loses two critical properties of real-world document corpora:

1. **Temporal structure** — both *within* a document (sequence of ideas, narrative flow) and *across* documents (chronological evolution of events, decisions, or topics).
2. **Informational distinctness** — vector similarity rewards redundancy. Two paraphrases of the same fact rank as well as two genuinely complementary pieces of information.

The result: LLMs receive a relevance-sorted "bag of chunks" rather than a coherent, time-ordered, non-redundant body of evidence.

This system addresses both shortcomings via a layered architecture combining temporal metadata, a lightweight relationship graph, and a multi-stage retrieval pipeline.

---

## 2. Goals & Non-Goals

### Goals
- Preserve **intra-document sequence** during retrieval.
- Preserve **inter-document temporal alignment** (events across docs maintain chronological coherence).
- Distinguish **additive** (reinforcing) from **complementary** (extending) chunks during retrieval and ranking.
- Return retrieved context to the LLM in **chronological order**, not similarity-ranked order.
- Keep the system **incrementally adoptable** — each layer should provide value standalone.

### Non-Goals
- Replacing the embedding model or vector DB (this design wraps them).
- Handling streaming/real-time ingestion (batch-oriented for v1).
- Full knowledge-graph construction (the relationship graph is lightweight and edge-typed, not a formal KG).
- Multilingual temporal extraction (English-first for v1).

---

## 3. Architecture Overview

Three ingestion layers, four retrieval stages.

```
┌─────────────────────────────────────────────────────────────┐
│                      INGESTION PIPELINE                     │
├─────────────────────────────────────────────────────────────┤
│  Layer 1: Temporally-Anchored Chunking                      │
│    └─ chunk + metadata (doc time, event time, sequence)     │
│  Layer 2: Dual Indexing                                     │
│    ├─ Vector index   (semantic similarity)                  │
│    └─ Temporal index (sorted by doc_time / event_time)      │
│  Layer 3: Relationship Graph                                │
│    └─ edges: sequential | temporal | topical                │
│       edge types: reinforces | extends                      │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                      RETRIEVAL PIPELINE                     │
├─────────────────────────────────────────────────────────────┤
│  Stage 1: Semantic Anchoring   (vector search → anchors)    │
│  Stage 2: Temporal Expansion   (pull neighbors in time)     │
│  Stage 3: Complementarity Filter (collapse `reinforces`)    │
│  Stage 4: Chronological Reordering (sort by time, not score)│
└─────────────────────────────────────────────────────────────┘
```

---

## 4. Data Structures

### 4.1 Chunk Schema

```python
@dataclass
class Chunk:
    # Identity
    chunk_id: str              # globally unique, e.g. "doc_42_chunk_07"
    doc_id: str                # parent document
    text: str                  # the chunk content
    embedding: list[float]     # vector representation

    # Temporal anchors
    doc_timestamp: datetime    # when the document was authored
    event_timestamps: list[datetime]  # times referenced inside the chunk
    event_time_span: tuple[datetime, datetime] | None  # optional, for range

    # Sequence
    intra_doc_sequence: int    # position within document (0-indexed)
    intra_doc_total: int       # total chunks in document
    predecessor_id: str | None
    successor_id: str | None

    # Topical / classification
    entities: list[str]        # extracted named entities
    claims: list[str]          # short factual claims (LLM- or NLI-extracted)
    topic_tags: list[str]      # optional: clustering or LLM-assigned labels
```

### 4.2 Graph Edges

```python
@dataclass
class Edge:
    source_chunk_id: str
    target_chunk_id: str
    edge_kind: Literal["sequential", "temporal", "topical"]
    edge_type: Literal["reinforces", "extends", "precedes"]
    weight: float              # 0.0–1.0 confidence
    rationale: str | None      # optional: LLM-generated explanation
```

**Edge semantics:**
- `sequential` — always intra-document, always `extends`, weight = 1.0
- `temporal` — cross-document, type = `precedes`, derived from event timestamps
- `topical` — same entity/claim discussed; type = `reinforces` (additive) or `extends` (complementary)

### 4.3 Indices

- **Vector index:** Any standard store (FAISS, Qdrant, pgvector, Chroma). Stores embedding + chunk_id.
- **Temporal index:** Two B-tree / sorted structures keyed by `doc_timestamp` and `event_timestamps[0]`. Interval tree if range queries on `event_time_span` are needed.
- **Graph store:** SQLite for v1 (edges table). Neo4j or in-memory networkx acceptable for v2 if traversal complexity grows.

---

## 5. Ingestion Pseudocode

```python
def ingest_document(doc: Document) -> None:
    # Step 1: Chunk with sequence preservation
    raw_chunks = chunk_with_overlap(
        doc.text,
        strategy="semantic_or_recursive",
        target_tokens=512,
        overlap=64
    )

    # Step 2: Extract temporal metadata
    doc_ts = doc.metadata.get("created_at") or infer_doc_timestamp(doc)

    chunks = []
    for i, raw in enumerate(raw_chunks):
        event_times = extract_event_times(raw)  # regex + LLM fallback
        entities = extract_entities(raw)
        claims = extract_claims(raw)             # LLM pass, optional in v1
        embedding = embed(raw)

        chunks.append(Chunk(
            chunk_id=f"{doc.id}_chunk_{i:04d}",
            doc_id=doc.id,
            text=raw,
            embedding=embedding,
            doc_timestamp=doc_ts,
            event_timestamps=event_times,
            event_time_span=span_from(event_times),
            intra_doc_sequence=i,
            intra_doc_total=len(raw_chunks),
            predecessor_id=f"{doc.id}_chunk_{i-1:04d}" if i > 0 else None,
            successor_id=f"{doc.id}_chunk_{i+1:04d}" if i < len(raw_chunks)-1 else None,
            entities=entities,
            claims=claims,
            topic_tags=[],
        ))

    # Step 3: Store in vector + temporal indices
    vector_index.upsert(chunks)
    temporal_index.upsert(chunks)

    # Step 4: Build edges
    build_sequential_edges(chunks)               # intra-doc
    build_temporal_edges(chunks, lookback_days=365)  # cross-doc, time-bounded
    build_topical_edges(chunks, similarity_threshold=0.85)
```

### 5.1 Topical Edge Construction (the hard part)

Determining `reinforces` vs. `extends` is the most consequential design decision. Three approaches, in increasing cost/fidelity:

1. **Embedding-only heuristic (cheap):** If cosine similarity > 0.92 AND entity overlap > 80%, mark `reinforces`. Otherwise `extends`. Crude but works for obvious duplicates.
2. **Claim overlap (medium):** Compare extracted `claims` lists. High Jaccard overlap → `reinforces`; partial overlap with new claims → `extends`.
3. **LLM-in-the-loop (expensive but accurate):** For candidate pairs, prompt an LLM: *"Does chunk B add new information beyond chunk A, or restate the same content?"* Cache aggressively.

**Recommendation for v1:** Start with (1), add (2) when claim extraction is in place, treat (3) as opt-in for high-value corpora.

---

## 6. Retrieval Pseudocode

```python
def retrieve(query: str, k: int = 10) -> list[Chunk]:
    # Stage 1: Semantic anchoring
    anchors = vector_index.search(embed(query), top_k=k * 2)

    # Stage 2: Temporal expansion
    expanded = set(anchors)
    for anchor in anchors:
        # Intra-doc neighbors (preserves narrative flow)
        if anchor.predecessor_id:
            expanded.add(get_chunk(anchor.predecessor_id))
        if anchor.successor_id:
            expanded.add(get_chunk(anchor.successor_id))

        # Cross-doc temporal neighbors (within a relevance window)
        time_window = derive_time_window(query, anchor)
        neighbors = temporal_index.range_query(
            start=anchor.doc_timestamp - time_window,
            end=anchor.doc_timestamp + time_window,
            topic_filter=anchor.entities
        )
        expanded.update(neighbors)

    # Stage 3: Complementarity filter (MMR-style, edge-aware)
    filtered = []
    for chunk in sorted(expanded, key=lambda c: c.similarity_to_query, reverse=True):
        if any(
            edge.edge_type == "reinforces" and edge.target_chunk_id in {c.chunk_id for c in filtered}
            for edge in graph.edges_from(chunk.chunk_id)
        ):
            continue  # skip; we already have an equivalent chunk
        filtered.append(chunk)
        if len(filtered) >= k:
            break

    # Stage 4: Chronological reordering
    return sorted(filtered, key=lambda c: c.event_timestamps[0] if c.event_timestamps else c.doc_timestamp)
```

### 6.1 Scoring Function

Where ranking is needed (Stage 1 and within Stage 3), use a tunable composite:

```
final_score = α · semantic_similarity
            + β · temporal_proximity_to_query
            + γ · complementarity_bonus
            - δ · redundancy_penalty
```

Suggested starting weights: α=0.6, β=0.2, γ=0.15, δ=0.05. Tune per corpus.

---

## 7. Implementation Phases

### Phase 1 — Minimum Viable Temporal RAG (1–2 weeks)
- Chunk schema with `doc_timestamp` + `intra_doc_sequence`
- Standard vector index
- Retrieval: Stage 1 + Stage 4 (semantic anchor → chronological reorder)
- **Validation:** Does ordered output improve LLM coherence on time-sensitive queries vs. baseline?

### Phase 2 — Temporal Expansion (1 week)
- Add temporal index (sorted by `doc_timestamp`)
- Implement Stage 2 (predecessor/successor + time-window expansion)
- **Validation:** Recall improvement on queries spanning multiple time periods.

### Phase 3 — Complementarity (2–3 weeks)
- Add entity + claim extraction to ingestion
- Build topical edges (start with heuristic, upgrade to LLM)
- Implement Stage 3 filtering
- **Validation:** Reduction in redundant chunks; coverage of distinct sub-topics.

### Phase 4 — Event-Time Awareness (optional, 1–2 weeks)
- Distinguish `doc_timestamp` from `event_timestamps`
- Re-key temporal index by event time for retrospective queries
- **Validation:** Performance on queries about past events written about later.

---

## 8. Open Questions for Iteration

1. **Chunking boundary strategy** — Fixed-token vs. semantic vs. heading-aware? Time-sensitive content may benefit from sentence-boundary chunking to keep dates intact within a chunk.
2. **Documents without timestamps** — Fallback strategy: inferred from filename? Skip temporal expansion? Treat as "always relevant"?
3. **Time-window derivation** — How wide should Stage 2's window be? Static, query-dependent, or learned?
4. **Reinforces threshold tuning** — How aggressive should the complementarity filter be? Risk of dropping useful context.
5. **Edge storage scale** — Topical edges grow quadratically in worst case. Need a similarity-gated construction (only check pairs that already cluster) and possibly periodic pruning.
6. **Evaluation methodology** — Need a benchmark of time-sensitive queries with human-judged "ideal" chunk orderings. RAGAS-style metrics extended with temporal coherence scoring.

---

## 9. Suggested Tech Stack (v1)

| Component | Choice | Rationale |
|---|---|---|
| Embedding | `text-embedding-3-large` or local BGE | Standard, swappable |
| Vector store | Qdrant or pgvector | Metadata filtering is first-class |
| Temporal index | pgvector + B-tree on timestamp, or SQLite | Co-locate with vector store |
| Graph store | SQLite (edges table) | Lightweight for v1, easy migration later |
| Entity extraction | spaCy or LLM | spaCy for speed, LLM for precision |
| Claim extraction | LLM (gpt-4o-mini or local) | Hard to do well without LLM |
| Orchestration | Plain Python; LangChain/LlamaIndex optional | Avoid framework lock-in early |

---

## 10. Success Criteria

A reasonable v1 succeeds if:
- LLM responses on time-sensitive queries show measurably better chronological coherence (human eval or rubric-based).
- Redundancy in retrieved context drops by ≥30% on corpora with known duplicate-heavy content.
- Total retrieval latency stays under 2× baseline RAG.
- The system degrades gracefully on documents missing temporal metadata.

---

## Appendix A: Concrete Example Walkthrough

**Corpus:** 200 incident reports, 2022–2024.
**Query:** *"How has our handling of database failover incidents evolved?"*

1. **Stage 1** retrieves 20 chunks semantically matching "database failover" — many from the same 4–5 high-severity incidents.
2. **Stage 2** expands by pulling each chunk's predecessor/successor (the "what we did next" sections) and cross-doc temporal neighbors (other failover incidents within 6 months).
3. **Stage 3** collapses duplicates: five chunks all describing the same root cause are reduced to one canonical chunk. Chunks describing *evolved* procedures across years are preserved as `extends`.
4. **Stage 4** orders the final 10 chunks chronologically.

The LLM receives a clean timeline: *"In Jan 2022, the team did X. In Aug 2022, after incident Y, they introduced Z. By mid-2023, procedure Q was standard. In Nov 2024..."* — exactly the narrative the query implied.

---

*End of v0.1. Iterate freely.*
