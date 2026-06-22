# Vector Databases

## Definition

A vector database is a system that stores high-dimensional embedding vectors and
supports approximate nearest-neighbor search over them. It is designed to retrieve
the most similar vectors to a query vector quickly.

## How to choose one

- First, estimate your vector count and required recall.
- Then, decide whether you need metadata filtering and multi-vector payloads.
- Finally, benchmark candidates on your own data before committing.

## Performance

- Benchmarks show HNSW indexes reach p99 latency under 10 ms at one million vectors.
- Recall above 0.95 is typical with tuned ef_search parameters.

## Caveats

- Warning: approximate search trades recall for speed; do not assume exact results.
- Avoid rebuilding the entire index on every write; use incremental upserts.
