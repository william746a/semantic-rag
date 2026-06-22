# Semantic-Tagged RAG Pipeline — Context Handoff

> **For:** a local implementation agent picking this up cold.
> **Purpose:** transfer the full design context, the *reasoning* behind each decision, and what's still open — so you can implement without re-deriving or undoing settled choices.
> **Companion file:** `semantic-rag-architecture-draft.md` holds the detailed data contracts and component diagram. This file holds the intent. Read this first.

---

## 1. What we're building

A RAG ingestion + retrieval pipeline that goes beyond plain semantic chunking by attaching **semantic roles** to document spans before/during chunking, so retrieval can match on *what a passage is and is about*, not only on lexical/embedding similarity.

The motivating concern that started the design: a single passage often carries **multiple nested, overlapping semantics simultaneously**, and standard chunkers capture none of them. The whole design exists to represent and exploit those layers.

**Worked domain (running example):** candidate/resume search. A resume line can be, at once, a list item (structural), a piece of evidence (rhetorical), and a tech-stack fact tied to an employer and domain (categorical).

---

## 2. The core idea: three orthogonal axes

Every span is described on three independent axes. Treat them as independent — do **not** collapse them into one tag space.

| Axis | Question it answers | Closed values? | Mechanism | Nesting type |
|---|---|---|---|---|
| **Structural** | what element is it? | yes | parser (no model) | positional |
| **Rhetorical** | what is it doing? | yes (fixed set) | small-model span classifier | by communicative scope |
| **Categorical** | what is it about? | **no** (open, growing) | NER + entity linking | by attribution/provenance |

Examples: Structural = `ListItem`, `Section`, `Table`. Rhetorical = `Definition`, `Caveat`, `ProceduralStep`, `Claim`, `Evidence`. Categorical = `Employer`, `Domain`, `TechStack`.

---

## 3. Load-bearing decisions (settled — do not undo)

Each is stated with the reasoning, because the reasoning is what protects it.

1. **Standoff annotation, never inline markup.**
   Semantics are emitted as separate `{start, end, tag, confidence, parent_id}` spans over immutable source text — *not* injected as inline `<caveat>…</caveat>` tags.
   *Why:* small models drop closing tags and mangle wrapped text; inline nesting is ambiguous. Spans-as-intervals make overlap and nesting trivial — which is the exact property the project needs. **This is the single decision that makes the nesting problem tractable; protect it.**

2. **Source text is immutable and stored once.**
   Everything downstream is a layer of offset references. No stage rewrites the source.

3. **Store chunk text once; multiply only vectors by role.**
   We rejected both "flatten + duplicate text" and "pure tree." The chosen third option: one canonical chunk payload addressed by `chunk_id`, a tree/graph for lineage, and **one vector per (chunk × role)**.
   *Why:* gets duplication's simple retrieval without storing text N times; dedup at synthesis is just by `chunk_id`.

4. **Embed the semantic path as a context prefix.**
   The root-to-node path (e.g. `Section > ProceduralStep > Caveat`) is rendered into a prefix before embedding each role-vector, so a nested span is embedded *aware of its lineage*.
   *Why:* generalizes Anthropic's contextual-retrieval trick from "document context" to "semantic path."

5. **Two pipelines that join at query time, not one mega-chunker.**
   - **Pipeline A (semantic/retrieval):** structural parse → rhetorical standoff annotation → role-aware chunker → path-prefixed multi-vector embedding → vector store. Owns fuzzy retrieval.
   - **Pipeline B (categorical/structured):** entity extraction → linking/normalization → property graph. Owns hard filters and facets.
   *Why:* the categorical axis is open-valued and is fundamentally entity-recognition + linking, not span classification. It's a filtering/faceting concern, not a boundary concern, so it must not overload the rhetorical annotator or the chunker. The two share only the immutable source text + offsets.

6. **Categorical entities stored once, canonicalized, with relationships as edges.**
   "Python used at three employers" = one `TechStack` node, three edges — not three copies.
   *Why:* the flatten-vs-tree problem reappears at the entity level; edges dissolve it.

7. **Query-side classification into the same taxonomy is mandatory.**
   None of the ingestion machinery is justified unless retrieval exploits the roles. The query must be decomposed into the same axes.
   *Why:* without it we've built infrastructure nothing uses. **This is the highest-risk component — treat it as load-bearing, not an afterthought.**

8. **Query join = constraint typing (gate vs preference), not a uniform filter.**
   Each query constraint is classified as a **gate** (hard filter) or a **preference** (soft scoring signal). Gates → graph filter; preferences → scoring term.
   See §5 for the full join logic — this is where most of the subtlety lives.

---

## 4. Rejected alternatives (do NOT reintroduce these)

- **Inline HTML-style tags injected by the model.** Rejected — see decision 1.
- **Open-ended taxonomy.** The *dimensions* are closed (selected per `doc_type` via predefined maps). Only categorical *values* are open. Don't let the rhetorical tag set drift open.
- **Treating categorical as a third annotation layer feeding the same chunker.** Rejected — it's a parallel structured-extraction path (Pipeline B).
- **Flatten-and-duplicate text** OR **pure-tree-only.** Rejected in favor of decision 3.
- **Uniform hard pre-filtering on all categorical constraints.** Rejected — see §5; it silently drops good candidates.
- **Hard-filtering on the *absence* of an entity.** Semantically wrong: a resume not mentioning Python ≠ candidate lacks Python. Absence/low-confidence = **unknown**, never **excluded**.

---

## 5. The query join (most subtle part — implement carefully)

The hard-vs-soft choice is a spectrum, resolved as **hybrid by constraint type**:

- **Gates** (work authorization, clearance, hard location): hard graph filter — but filter only on **known-presence above a confidence threshold**. Absent / low-confidence is treated as *unknown*, not excluded.
- **Preferences** (tech, domain, seniority): soft term in the scoring function, not a filter.
- **Fuzzy categorical matching:** both gates and preferences match via ontology/embedding expansion over the entity space, so "fintech" hits "payments/banking/trading" and an unnormalized value degrades to a near-miss instead of a silent zero.
- **Relaxation ladder:** if the gated set falls below *k*, relax constraints in a predefined priority order.

**Scoring (preferences + semantic intent):**
```
score = α·semantic_sim + β·Σ(preference_match · weight) + γ·quantitative_fit
```
α/β/γ are config, tuned against an eval set.

**The principle behind all of this — carry it forward:** in recruiting, a false negative (dropping a qualified candidate) is costly and invisible; a false positive is cheap (a human reviews it). This asymmetry biases the entire join toward **soft-over-hard on extracted entities**, reserving hard gates for high-confidence, non-negotiable facts. Keep every exclusion **auditable** (each drop carries a reason).

---

## 6. Tooling map (starting points, not mandates)

| Stage | Candidate primitive |
|---|---|
| Structural parse | Unstructured.io, Docling |
| Rhetorical annotation | small LLM; LlamaIndex metadata extractors **adapted to run pre-chunk, section-scoped** (they default to post-chunk) |
| Base chunk boundaries | LangChain `SemanticChunker`, Chonkie — but annotation spans act as **hard boundary constraints that override** embedding-derived boundaries |
| Vector store | Qdrant / Weaviate / LanceDB (need multi-vector-per-payload + metadata filtering) |
| Entity extraction + linking | NER + linking against a controlled vocabulary |
| Graph store | Neo4j / Memgraph (property graph) |
| Query fusion | reciprocal-rank-fusion or weighted; custom reranker |

---

## 7. Suggested implementation order

1. **Substrate first:** Document Store with immutable `source_text` + offset model. Everything references this.
2. **Pipeline A skeleton, structural only:** parse → chunk on structure → embed (no roles yet). Establishes a working baseline.
3. **Add rhetorical standoff annotation** and make the chunker honor spans as boundary constraints. Add the path-prefix and multi-vector-per-role embedding.
4. **Pipeline B in parallel:** entity extraction → linking → graph.
5. **Query path:** decomposition → constraint typing → gate filter + soft scoring → fusion.
6. **Eval harness** (see §8, item 6) — stand this up early enough to validate step 3 actually beats the step-2 baseline.

---

## 8. Open questions to resolve (carried forward)

1. **Tagset override:** allow user-provided taxonomy? Validated schema vs free-form?
2. **Graph traversal entry point:** skill-rooted or employer-rooted default (edges make it mostly moot, but a default is still needed).
3. **Entity-linking target:** maintained controlled vocab vs external KB — affects long-tail tech-name recall.
4. **Scoring weights:** α/β/γ tuning methodology + eval set.
5. **Confidence calibration:** the gate threshold (decision §5) is only meaningful if extractor confidence is calibrated. **Highest-leverage open item** — the whole unknown-vs-absent logic depends on it.
6. **End-to-end eval:** how do we prove role-aware retrieval beats a plain semantic baseline? If it doesn't, Pipeline A's complexity isn't earning its keep. Build this early.

---

## 9. One-paragraph summary (if you read nothing else)

Immutable source text gets two parallel ingestion passes. Pass A annotates rhetorical roles as standoff spans over a parser-derived structural skeleton, chunks the text once while honoring those spans as boundaries, and emits one path-prefixed vector per (chunk × role) into a vector store. Pass B extracts and canonicalizes categorical entities into a property graph. At query time the query is decomposed into the same axes; gate constraints hard-filter the graph (on known-presence only, never absence), preference constraints become soft scoring signals over vector results, and the two are fused — biased toward soft-over-hard because dropping a qualified candidate is the expensive error. The query-side classifier and the confidence calibration behind the gates are the two highest-risk pieces.
