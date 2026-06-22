# Retrieval-Augmented Generation

## Definition

Retrieval-augmented generation is a technique where a language model is given
relevant documents retrieved from an external store, so its answers are grounded in
that retrieved context rather than only its parameters.

## How to build a pipeline

- First, chunk your documents into retrievable passages.
- Then, embed the chunks and store them in a vector index.
- Finally, retrieve the top passages per query and pass them to the model.

## Caveats

- Caution: poor chunk boundaries fragment meaning and hurt retrieval quality.
- Note that retrieval quality, not model size, is usually the limiting factor.

## Evidence

- Measured results show grounding reduces hallucination rates substantially on
  knowledge-intensive question answering benchmarks.
