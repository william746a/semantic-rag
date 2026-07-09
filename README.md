# semantic-rag

An eval-first testbed for **semantic-tagged (role-aware) RAG**. It exists to answer
one question (handoff section 8.6): *does attaching semantic roles to spans and
exploiting them at retrieval actually beat a plain semantic baseline?* If it does
not, the extra machinery is not earning its keep.

The design intent lives in [`semantic-rag-handoff.md`](semantic-rag-handoff.md)
(read first) and the data contracts in
[`semantic-rag-architecture-draft.md`](semantic-rag-architecture-draft.md). The
settled, load-bearing decisions are pinned in [`DECISIONS.md`](DECISIONS.md) and
enforced by contract tests.

## Core idea

A pipeline is a composition of swappable stages; an **experiment** is a named wiring
of those stages. The named experiments form the eval-design's baseline ladder, each
rung isolating one claimed contribution over a shared corpus and golden set:

| rung | experiment        | isolates |
|------|-------------------|----------|
| B0   | `flat`            | plain-RAG floor: fixed-size chunks, no structure |
| B1   | `baseline`        | value of free structure (structural chunking) |
| B2   | `tree`            | single discourse-tree retrieval (the real prior-art baseline) |
| B3   | `spans_no_filter` | multi-label spans for boundaries only, no role use |
| B4   | `role_aware`      | role-as-filter + multi-vector-per-role + path-prefix |
| B4'  | `role_aware_llm`  | B4 with LLM annotator + LLM query classifier (OpenRouter) |

The eval harness runs any set of experiments over a domain and prints a side-by-side
comparison: recall@k, MRR, nDCG, plus role precision/recall, query-classifier
accuracy, and token-level span F1 - reported **per axis-alignment bucket (A0-A5)**,
never only pooled (see `semantic-rag-eval-design.md` sections 4-5). Pass `--budget`
to hold retrieved-context length fixed across rungs with different chunk sizes.

```
data/corpus/<domain>/*.md   ->  parse -> annotate -> chunk -> embed -> vector store
data/golden/<domain>.yaml   ->  query -> (classify) -> retrieve -> metrics -> report
```

## Quickstart

```bash
make install            # base deps (deterministic hashing embedder, no torch)
make test               # unit + guardrail + end-to-end smoke tests
make compare            # baseline vs role_aware on the recruiting domain
```

For real local embeddings (sentence-transformers / all-MiniLM-L6-v2):

```bash
make install-st         # adds torch + sentence-transformers
make eval               # uses SEMRAG_EMBEDDING_BACKEND=sentence-transformers
```

The embedding backend is config-driven (`.env` / `SEMRAG_*`, see `.env.example`); it
falls back to the offline hashing embedder if sentence-transformers is not installed.

## Notebook walkthrough

[`notebooks/experiments.ipynb`](notebooks/experiments.ipynb) demonstrates every
component end to end - parse, annotate, chunk, embed, classify, retrieve, and run the
eval harness - and shows how to register and compare your own experiment.

```bash
make notebook           # installs the .[notebook] extra and opens it in Jupyter Lab
```

## CLI

```bash
semrag list                                  # experiments + domains
semrag compare --domain recruiting           # the full B0-B4 ladder
semrag compare --domain recruiting --budget 400   # fixed-context fair comparison
semrag eval baseline role_aware_llm --domain recruiting   # LLM stages (needs key)
semrag ingest role_aware --domain recruiting # build + persist an index
```

The LLM-backed stages read `OPENROUTER_KEY` from this repo's `.env` or the
workspace-level `../.env` (see `.env.example`); completions are disk-cached in
`.llm-cache/` so re-runs cost nothing.

## Layout

| Path | Purpose |
|---|---|
| `src/semrag/model/` | Immutable data model (standoff offsets over `source_text`) |
| `src/semrag/interfaces/` | Stage + store Protocols; deferred Pipeline B / join seams |
| `src/semrag/stages/` | Parser, annotator, chunkers, embedders (>=2 where comparison matters) |
| `src/semrag/query/` | Query-side role classifier, retrievers, join stub |
| `src/semrag/stores/` | Local numpy vector store; Qdrant/Neo4j placeholders |
| `src/semrag/embedding/` | sentence-transformers + hashing-fallback models |
| `src/semrag/domains/` | Domain-agnostic core + `recruiting` / `general` adapters |
| `src/semrag/experiments/` | Named stage wirings (`baseline`, `role_aware`) |
| `src/semrag/eval/` | Harness, metrics, comparison report |
| `data/` | Seed corpora + golden query sets |

## Deferred (seams reserved)

Pipeline B (entity extraction -> linking -> property graph), the gate/preference
query join, and extractor confidence calibration are stubbed behind interfaces. See
`DECISIONS.md` 0005-0008 and the open questions in the handoff.
