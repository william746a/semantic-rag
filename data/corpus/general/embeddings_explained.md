# Text Embeddings

## Definition

A text embedding is a dense vector that represents the meaning of a piece of text,
so that semantically similar texts are mapped to nearby vectors in the space.

## How to use them

- First, choose an embedding model suited to your domain and language.
- Then, embed your texts in batches for efficiency.
- Finally, compare vectors with cosine similarity to find related items.

## Caveats

- Caution: embeddings from different models are not comparable; do not mix them.
- Note that very long texts should be split before embedding or meaning is diluted.

## Evidence

- Benchmarks show domain-tuned embedding models improve retrieval recall noticeably
  over generic ones on specialized corpora.
