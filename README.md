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

For the project story, current findings, and why these approaches may matter, start
with [`NARRATIVE.md`](NARRATIVE.md). For unfamiliar terminology and metrics, see
[`GLOSSARY.md`](GLOSSARY.md). For the working thesis on chunking, embedding, tagging,
and graph/temporal strategies, see [`reports/THESIS.md`](reports/THESIS.md).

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

[`notebooks/hypothesis_lab.ipynb`](notebooks/hypothesis_lab.ipynb) is the thesis-driven
lab: one section per hypothesis (chunking, embedding, tagging, graph, temporal,
routing) with tweakable comparisons and explicit open-work markers.

```bash
make notebook           # installs the .[notebook] extra and opens it in Jupyter Lab
```

## CLI

```bash
semrag list                                  # experiments + domains
semrag compare --domain recruiting           # the full B0-B4 ladder
semrag compare --domain recruiting --budget 400   # fixed-context fair comparison
semrag eval baseline role_aware_llm --domain recruiting   # LLM stages (needs key)
semrag ablate roles|join|reinforce           # one-toggle ablation groups (eval-design 6)
semrag report --include-llm                  # decision report (eval-design 7 + temporal 10)
semrag ingest role_aware --domain recruiting # build + persist an index
```

`semrag report` writes `reports/decision_report.md`: the per-stratum go/no-go
verdicts (B4 vs B2 on A3, categorical-axis value, hard-vs-hybrid false-negative
cost, annotator-as-binding-constraint) plus the temporal success criteria.

The LLM-backed stages read `OPENROUTER_KEY` from this repo's `.env` or the
workspace-level `../.env` (see `.env.example`); completions are disk-cached in
`.llm-cache/` so re-runs cost nothing.

## Layout

| Path | Purpose |
|---|---|
| `src/semrag/model/` | Immutable data model (standoff offsets over `source_text`) |
| `src/semrag/interfaces/` | Stage + store Protocols (incl. Pipeline B + join) |
| `src/semrag/stages/` | Parsers, annotators, chunkers, embedders, entity extractors |
| `src/semrag/query/` | Role classifiers, constraint extraction, retrievers, gate/preference join |
| `src/semrag/stores/` | Local numpy vector store; SQLite property graph |
| `src/semrag/llm/` | OpenRouter client with disk-cached completions |
| `src/semrag/embedding/` | sentence-transformers + hashing-fallback models |
| `src/semrag/domains/` | Domain adapters + controlled vocabularies (`data/vocab/`) |
| `src/semrag/experiments/` | Named stage wirings (the ladder + `full_join*`) |
| `src/semrag/eval/` | Harness, stratified metrics, comparison report |
| `data/` | Seed corpora, golden query sets, controlled vocabularies |

## Pipeline B (categorical / structured path)

`full_join` / `full_join_llm` add entity extraction (controlled-vocab scan or LLM)
into a SQLite property graph - entities stored once, mention edges carry standoff
provenance - and a **gate/preference query join**: gates stratify on known-presence
(absence = unknown, never excluded), preferences add a soft scoring term, both match
through fuzzy vocabulary expansion, and a relaxation ladder keeps the result set
filled. Every drop is audited; relevant-doc drops surface as `rel_drops` in the
report (the false-negative cost asymmetry from the handoff, section 5).

Still open: extractor confidence calibration (handoff open question 5).

## Temporal RAG (temporal_rag_design.md)

The temporal design runs as three more experiments over the `incidents` domain
(17 dated incident reports with planted evolution arcs and near-duplicate pairs):

- `temporal_min` - design Phase 1: semantic anchoring + chronological reordering.
- `temporal_full` - all four stages: anchor -> temporal expansion (predecessor/
  successor + topic-gated time-window range query) -> complementarity filter
  (collapse `reinforces` duplicates via the shared relationship graph) -> reorder.
- `temporal_full_llm` - the reinforces/extends judgment made by the LLM per
  candidate pair (design 5.1 option 3; catches paraphrase duplicates the cosine
  heuristic misses). Cached like all completions.

Scored with Kendall's tau against gold chronological order (`chronological: true`
golden queries) and a redundancy rate over annotated `duplicate_clusters`:

```bash
semrag eval baseline temporal_min temporal_full --domain incidents --k 8
```

First live run: order_tau 0.333 (baseline) -> 1.000 (temporal); redundancy
0.090 -> 0.065 (-28%); recall unchanged. The MRR/nDCG drop on evolution queries is
the designed trade (time order instead of similarity order) - see DECISIONS T005.
