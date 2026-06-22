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
of those stages. Two ship today, sharing one corpus and one golden set:

- `baseline` - structural parse, structural chunking, plain embedding, plain search.
- `role_aware` - adds heuristic rhetorical annotation, role-aware chunking,
  path-prefixed multi-vector-per-role embedding, **and a query-side role classifier**
  so retrieval genuinely exploits roles (handoff decision 7), not just embeds them.

The eval harness runs any set of experiments over a domain and prints a side-by-side
comparison (recall@k, MRR, nDCG).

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
semrag compare --domain recruiting           # baseline vs role_aware
semrag eval baseline role_aware --domain general -k 5
semrag ingest role_aware --domain recruiting # build + persist an index
```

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
