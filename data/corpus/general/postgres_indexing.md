# PostgreSQL Indexing

## Definition

An index in PostgreSQL is a data structure that speeds up row lookups by avoiding a
full table scan for matching queries.

## How to choose an index

- First, identify the columns used in your WHERE and JOIN clauses.
- Then, create a B-tree index for equality and range queries.
- Finally, consider GIN or partial indexes for specialized access patterns.

## Caveats

- Caution: every index slows down writes and consumes storage; do not over-index.
- Avoid indexing low-cardinality columns where a scan is cheaper.

## Evidence

- Measured results show a well-chosen B-tree index can reduce query latency from
  seconds to milliseconds on large tables.
