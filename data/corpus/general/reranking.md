# Reranking Retrieved Results

## Definition

Reranking is a second-stage step where a more expensive model reorders an initial
set of retrieved candidates to put the most relevant results first.

## How to add reranking

- First, retrieve a generous candidate set with fast vector search.
- Then, score each candidate against the query with a cross-encoder reranker.
- Finally, keep the top results after reranking for the final context.

## Caveats

- Caution: rerankers add latency; do not rerank thousands of candidates per query.
- Note that a reranker cannot recover documents the first stage failed to retrieve.

## Evidence

- Measured results show cross-encoder reranking improves nDCG substantially over
  embedding-only retrieval on hard queries.
