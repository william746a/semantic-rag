# HNSW Indexes

## Definition

Hierarchical Navigable Small World (HNSW) is a graph-based index for approximate
nearest-neighbor search that connects vectors in layered proximity graphs.

## How it works

- First, vectors are inserted into a multi-layer graph with long-range links on top.
- Then, search greedily descends layers following the nearest neighbors.
- Finally, the ef_search parameter trades recall against query latency.

## Performance

- Benchmarks show HNSW reaches p99 latency under 5 ms at one million vectors.
- Recall above 0.97 is achievable with a higher ef_search setting.

## Caveats

- Warning: HNSW memory grows with the number of links per node; tune M carefully.
- Avoid very high ef_construction unless build time is not a concern.
