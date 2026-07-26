# semantic-rag Glossary

This glossary explains terms used in `README.md`, `NARRATIVE.md`, and the performance
reports. It is written for readers who know basic RAG but are new to this project's
specific design and evaluation vocabulary.

## Core RAG Terms

### RAG

Retrieval-Augmented Generation. A system retrieves relevant context from a corpus and
passes that context to an LLM so the answer can be grounded in source material.

### Corpus

The collection of source documents being searched. In this project, examples include
the recruiting corpus, the general technical-doc corpus, and the incidents corpus.

### Chunk

A slice of a document used as a retrieval unit. In semantic-rag, chunks reference the
original source text by offsets rather than copying the text into every downstream
object.

### Embedding

A numeric vector representation of text. Similar text should have similar vectors,
which lets the system search by semantic similarity instead of exact keyword match.

### Vector Store

An index that stores embeddings and supports nearest-neighbor search. semantic-rag
currently uses a local in-process vector store for experiments.

### Semantic Similarity

How close a query and a chunk are in embedding space. Plain RAG usually ranks chunks
mostly by this signal.

### Top-k

The number of retrieved results returned for a query. For example, `k=10` means the
retriever returns the top 10 results.

### Context Budget

A fixed limit on how much retrieved text can be used. The report often uses a
400-word budget so experiments with different chunk sizes can be compared fairly.

## semantic-rag Concepts

### Semantic Role

What a passage is doing in context. Examples include `Evidence`, `Skill`,
`Requirement`, `Definition`, `Caveat`, and `ProceduralStep`.

### Role-Aware Retrieval

Retrieval that uses semantic roles, not just topical similarity. For example, if the
query asks for evidence of Python experience, the system should prefer chunks tagged
as evidence, not just chunks that mention Python.

### Standoff Annotation

Annotation stored separately from the source text as offsets such as `start` and
`end`. The source text is not rewritten with inline tags. This makes overlapping and
nested annotations safer.

### Immutable Source Text

The source document text is stored once and never modified. Every parser, annotator,
chunker, and retriever references that original text.

### Structural Axis

The document-shape layer: title, section, list item, table, code block, and similar
layout or markup-derived structure.

### Rhetorical Axis

The communicative role layer: evidence, claim, requirement, caveat, definition, step,
and similar labels describing what a span is doing.

### Categorical Axis

The entity/facet layer: employer, domain, technology stack, platform, incident topic,
and similar facts about what the text is about.

### Multi-Label Span

A span that can carry more than one role or relationship. This matters because a
single resume bullet can be both a skill signal and evidence of impact.

### Multi-Vector-Per-Role Indexing

The project stores one chunk of text once, but can create multiple embeddings for it,
one for each role. This gives retrieval sharper role-specific views without
duplicating the source text.

### Path-Prefixed Embedding

An embedding technique where the chunk text is prefixed with its structural and
semantic path before embedding. This gives the embedding model more context, such as
the section and role in which the text appears.

### Semantic Dilution

The problem where one embedding has to represent several different meanings in the
same chunk. Multi-vector-per-role indexing is intended to reduce this dilution.

### Query-Side Role Classification

Classifying the user's query into the same role taxonomy used at indexing time. If
the query asks for a requirement, evidence, or caveat, the retriever can use that
intent.

### Heuristic Classifier

A rule-based query classifier. It is cheap and offline, but the current report shows
it is much less accurate than the OpenRouter-backed classifier.

### LLM Classifier

An LLM-backed query classifier. In the current report, the OpenRouter-backed
classifier improves classifier accuracy from 0.167 to 0.738.

### Annotator

A stage that labels document spans with roles or entities. semantic-rag has heuristic
and LLM-backed annotators.

### Confidence Calibration

Checking whether confidence scores from annotators or extractors actually correspond
to correctness. This is important before using confidence thresholds for filtering.
Helpers live in `semrag.eval.calibration` (precision@threshold, coverage, reliability
bins, expected calibration error). The `confidence` ablation group sweeps chunker
`min_confidence` at 0.0 / 0.5 / 0.65 / 0.8.

### Expected Calibration Error (ECE)

A summary of how far average confidence drifts from accuracy across confidence bins.
Lower is better; 0.0 is perfectly calibrated.

### Mixed-Stage LLM Isolation

Experiments that swap only one OpenRouter-backed stage at a time:

- `role_aware_llm_classifier_only` — heuristic annotator + LLM classifier
- `role_aware_llm_annotator_only` — LLM annotator + heuristic classifier
- `full_join_llm_classifier_only` — graph join with LLM classifier only

These isolate whether classifier quality or annotator quality is binding.

## Pipeline and Graph Terms

### Pipeline A

The semantic retrieval path: parse structure, annotate rhetorical roles, chunk, embed,
and retrieve from vectors.

### Pipeline B

The categorical/structured path: extract entities, normalize them, store them in a
graph, and use that graph during query-time retrieval.

### Property Graph

A graph with nodes and edges that can carry properties. semantic-rag uses a SQLite
property graph for entities, mentions, and temporal relationships.

### Entity

A canonical object such as `python`, `kubernetes`, `fintech`, or an employer name.
The same entity should be stored once even if mentioned many times.

### Mention Edge

An edge recording where an entity was mentioned in a document, including provenance
such as document id, offsets, and confidence.

### Controlled Vocabulary

A maintained list of canonical entities and aliases. For example, `postgres` can
normalize to `postgresql`, and `payments` can map to the broader `fintech` domain.

### Fuzzy Categorical Matching

Matching constraints through canonical names and aliases instead of exact strings.
This lets a query for fintech match mentions of payments, banking, or trading.

### Gate

A hard or hard-ish constraint, such as "must have X." In semantic-rag, gates operate
only on known presence and should not treat missing evidence as proof of absence.

### Preference

A soft constraint that should improve a result's score but not exclude other results.
Technology preferences and domain preferences are often modeled this way.

### Known-Presence Gating

Filtering or prioritizing only when the graph has positive evidence that a document
matches a constraint. If the graph has no evidence either way, the document is
unknown, not disqualified.

### Unknown-Aware Filtering

The design principle that missing extracted facts should not silently exclude a
document. This is important when entity extraction is incomplete.

### Relaxation Ladder

A fallback strategy used when strict gates cannot fill the result set. The system
softens constraints so retrieval does not return too few results.

### Audited Drop

A result that was excluded or pushed out of the top-k with an explicit reason recorded
in the retrieval audit trail.

### Relevant Drop / `rel_drops`

A relevant document that was dropped by the join logic. This is tracked separately
because false negatives can be costly and hard to notice.

## Temporal RAG Terms

### Temporal Retrieval

Retrieval that considers time, sequence, and chronology rather than returning only a
similarity-ranked bag of chunks.

### Temporal Metadata

Time-related fields on a chunk, such as document timestamp, event timestamps,
intra-document sequence, predecessor id, and successor id.

### Temporal Index

An index that can find chunks by time range and optional topic filters.

### Semantic Anchoring

The first temporal retrieval stage: use vector search to find semantically relevant
anchor chunks before expanding around them in time.

### Temporal Expansion

Adding related chunks near the anchors, such as predecessor/successor chunks or chunks
from nearby dates on the same topic.

### Chronological Reordering

Sorting retrieved context by time before giving it to the LLM. This can reduce
similarity-ranking metrics while improving answer coherence for history questions.

### Complementarity Filter

A filter that tries to keep chunks that add new information and skip chunks that only
repeat already-selected content.

### Reinforces Edge

A relationship meaning one chunk restates or duplicates the same information as
another chunk.

### Extends Edge

A relationship meaning one chunk adds new information beyond another chunk.

### Redundancy

The amount of duplicate or near-duplicate information in retrieved results. Lower is
better when the user needs diverse evidence.

## Evaluation Buckets

### B0-B4 Ladder

The baseline ladder used to isolate which part of the design helps:

- `B0` / `flat`: plain fixed-size chunking.
- `B1` / `baseline`: structural chunking only.
- `B2` / `tree`: single-tree prior-art-style retrieval.
- `B3` / `spans_no_filter`: role-aware spans affect boundaries but not retrieval.
- `B4` / `role_aware`: full role-aware retrieval with role vectors and path prefixes.

### Axis-Alignment Buckets

The A0-A5 query buckets used to avoid hiding effects in pooled averages.

### A0 - Unaligned

Queries that should not benefit much from roles or graph structure. Large gains here
may indicate a mislabeled bucket or an artifact.

### A1 - Single-Role Rhetorical

Queries targeting one rhetorical role, such as requirements or evidence. Role-aware
retrieval is expected to help.

### A2 - Single-Axis Categorical

Queries targeting one categorical facet, such as a domain or technology. Pipeline B is
expected to help more than role vectors.

### A3 - Multi-Role Same Chunk

Queries needing multiple roles co-located in the same chunk, such as "Python
demonstrated by shipped systems, not just listed." This is the key semantic-dilution
bucket.

### A4 - Mixed-Axis

Queries involving both rhetorical and categorical needs, such as evidence in a
specific domain. Both role classification and graph/entity matching can matter.

### A5 - Multi-Hop / Relational

Queries requiring relationships between entities or documents. Role-aware vectors
alone are not expected to help much; graph retrieval is the better fit.

## Metrics

### Recall@k

The fraction of relevant documents found in the top `k` results. Higher is better.
Recall says whether the system found the right documents somewhere in the result set,
not whether it ranked them first.

### MRR

Mean Reciprocal Rank. This rewards placing the first relevant result near the top.
If the first relevant result is ranked first, that query scores 1.0; if it is ranked
second, it scores 0.5.

### nDCG@k

Normalized Discounted Cumulative Gain. This rewards ranking relevant results higher,
while still giving partial credit when relevant results appear lower in the top `k`.
It is useful for comparing ranking quality.

### Role Precision

Of the roles retrieved, how many match the roles requested by the query. Higher means
the retriever is pulling the right kind of passage, not just the right topic.

### Role Recall

How many of the requested roles were represented in the retrieved results.

### Classifier Accuracy

How well the query classifier's predicted roles match the gold roles for a query.
In this project it is based on set overlap, not simple exact-match classification.

### Span F1

Token-level overlap between retrieved text and gold evidence spans. It measures
whether the retrieved context includes the exact evidence, not just the right
document.

### Kendall Tau / `order_tau`

A ranking-correlation metric used here for chronological order. A score of 1.0 means
the retrieved relevant documents are in the same order as the gold timeline.

### Redundancy Rate

The share of retrieved results that duplicate information already represented by
another retrieved result. Lower is better for diverse context.

### Delta

The difference between two metric values. For example, nDCG 0.905 vs 0.810 is a
delta of +0.095.

### Guardrail Metric

A metric or bucket used to ensure a new feature does not help in suspicious ways or
break expected behavior. A0 and A5 act as guardrail buckets for role-aware retrieval.

## Experiment Names

### `flat`

Plain fixed-size chunking with no structure or roles.

### `baseline`

Structural chunking with plain embeddings and plain retrieval.

### `tree`

Single discourse-tree-style retrieval, used as the more serious prior-art baseline.

### `spans_no_filter`

Uses role spans for chunk organization but does not use roles during retrieval.

### `role_aware`

The main heuristic role-aware retriever: rhetorical annotation, role-aware chunking,
path-prefixed role vectors, and heuristic query classification.

### `role_aware_llm`

The LLM-backed role-aware variant using OpenRouter-backed annotation and query
classification.

### `full_join`

Role-aware retrieval plus Pipeline B graph join with controlled-vocabulary entity
extraction.

### `full_join_llm`

The graph-join variant with LLM-backed stages where applicable.

### `temporal_min`

The minimal temporal retriever: semantic anchoring plus chronological reordering.

### `temporal_full`

The full temporal retriever: semantic anchoring, temporal expansion, complementarity
filtering, and chronological reordering.

### `temporal_full_llm`

The temporal retriever with an LLM-backed judge for `reinforces` versus `extends`
relationships.

## Common Interpretive Caveats

### Pooled Metrics Can Hide the Effect

If role-aware retrieval is averaged over all query types, its real gains can be
diluted by queries where roles should not help. This is why the report emphasizes
A0-A5 buckets.

### Higher nDCG Is Not Always the Temporal Goal

Temporal retrieval may intentionally reorder results chronologically instead of by
similarity. That can reduce nDCG/MRR while improving `order_tau` and answer coherence
for timeline questions.

### No Relevant Drops Does Not Prove Hard Filtering Is Safe

The current golden set does not strongly stress sparse graph facts. Hard filtering can
still be risky because extractor misses can create false negatives.

### LLM Classification and LLM Annotation Are Different Bets

OpenRouter improves query classification strongly, but the full LLM pipeline does not
yet improve retrieval. The classifier may be ready before the annotator is calibrated.
