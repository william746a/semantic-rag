# Chunking Strategies for Retrieval

## Definition

Chunking is the process of splitting documents into smaller passages that can be
embedded and retrieved independently.

## How to chunk

- First, decide on a chunk size that balances context against precision.
- Then, prefer splitting on semantic or structural boundaries, not fixed characters.
- Finally, add overlap between chunks so meaning is not severed at boundaries.

## Caveats

- Warning: chunks that are too large dilute the embedding and hurt retrieval.
- Avoid splitting mid-sentence; poor boundaries fragment meaning and lower quality.

## Evidence

- Measured results show boundary-aware chunking improves answer quality over naive
  fixed-size splitting on long documents.
