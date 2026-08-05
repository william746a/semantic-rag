# Roadmap and Handoff

**Date:** 2026-07-26, with a 2026-08-02 increment (§0.1, §4, §7).
**Audience:** an agent picking this project up cold.
**Status:** everything below is measured. Where a number is soft, it says so.

> **2026-08-02 — §1's table is stale and §4 items 1–5 have moved.** Read
> [`§0.1 What changed`](#01-what-changed-2026-08-02) next, and
> [`FINDINGS §0.6`](context-provisioning/FINDINGS.md) before trusting any chunk number.
> **Nothing in that increment was measured on `all-MiniLM-L6-v2`** — the environment that
> did the work could not download it. The re-baseline is the first job for whoever has a
> machine that can.

## 0.1 What changed (2026-08-02)

Five of the nine §4 items are implemented; **none of them is confirmed**, because every
number in the increment comes from the deterministic hashing embedder (see §7).

| # | Item | State |
|---|---|---|
| 1 | Chunk metric | **Done.** Graded by coverage; DECISIONS 0012. Off-switch `SEMRAG_CHUNK_METRIC=overlap`, both reported side by side. `flat`'s size premium is gone. |
| 2 | Bundle store as candidate source | **Done.** `facet_join` recalls qualifying documents the pool is missing; off-switch `facet_join_no_recall`. **Delivers only at k=3–5 on this corpus**: at k=2 every recalled provision is cut by the top-k, and at k≥6 the pool already holds them (see §4 item 2a — the first report of this said "fires at k=2", which read the audit rather than the window). |
| 3 | Classifier abstention | **Code done, unmeasured.** `role_aware_llm_classifier_abstain` + `classifier` ablation group. No `OPENROUTER_KEY` in the working environment. |
| 4 | Entity-free A3 queries | **Done.** n=5 → n=10, all with gold spans. |
| 5 | A1 gold-span coverage | **Done.** 2 of 7 → 7 of 7. A1 was reporting 0.000 chunk_ndcg for every rung because it was unmeasured, and it is where the role boost shows best. |
| — | **New: query cues could not fire** | **Fixed.** 25 of 31 role-targeted queries predicted no role at all; `proficien\b` and `responsib\b` matched nothing, `skill\b` missed "skills". Off-switch `role_legacy_cues`. Classifier accuracy 0.145 → 0.387 **and retrieval slightly worse** — see §4a. |
| 6–9 | binding isolation, corpus scale, calibration, agentic rung | Untouched. |
| — | **New: answer-level scoring** | `semrag answers` — evidence_recall of an *answer* against gold spans, extractive (ceiling, offline) or `--llm`. First output-level metric in the project. |
| — | **New: paired bootstrap intervals** | `semrag compare --ci`, per bucket and pooled. No comparison in this repo had ever carried one. |
| — | **New: compliance metric + `semrag unification`** | The behavioural half FINDINGS §0.8 could not see: three deterministic checks plus a judge, 12 instruction-bound needs, three admission policies, and a per-block counterfactual answering "what does this instruction file buy?". **Built and tested, never run against a model** — see [`UNIFICATION-RUNBOOK.md`](context-provisioning/UNIFICATION-RUNBOOK.md), which pre-registers what each outcome means. One half is already answered offline: typed admission varies by need (`need_dependence` 0.58), so the need-independence falsifier is not triggered. |
| — | **New: ledger origins + `semrag displacement`** | `semrag.provisioning` — provision record, ledger, three real origins (`retrieved`, `authored`, `derived`), fixed cause attribution. The unification premise is measured for the first time (FINDINGS §0.8): the cost of partitioning is steep below ~40% authored share and indistinguishable above it, but the *benefit* of authored context is behavioural and no instrument here can see it. |

**Owed before any of this is a result — in priority order:**

1. **Re-baseline the whole ladder on MiniLM** and diff against FINDINGS §0.1–§0.5. Six
   changes landed; each was measured on an embedder none of the published numbers use.
2. **Run the `classifier` ablation group with a key.** Item 3 is a prediction until then.
3. **Run `composition` at the real k** to find out whether recall reaches the 0.832 A6
   query, or whether it is inert everywhere that matters.
4. **Decide the annotation-side morphology question** (§4a) — it is the same defect class
   as the query-cue one, and it changes the index rather than only the query.
5. **Re-read `§2.5`/`§2.6` of FINDINGS** in light of the classifier result: a 2.7× more
   accurate classifier made retrieval *worse*, without an LLM anywhere in the loop.
6. **Do not read FINDINGS §0.8 as a win for unification.** `unified` converging on
   `retr-only` means the metric's optimal policy is deleting the instruction file, which
   proves the experiment sees only the cost side. The transferable result is the ratio:
   partitioning costs nothing below ~40% authored share and everything above ~100%.
7. **Stop quoting the 30%-of-tokens figure.** FINDINGS §0.7 measures it at answer level:
   at 25.6% of baseline's tokens the deficit is −0.147 [−0.247, −0.053]; parity arrives at
   ~42%. The publishable blocker is **n**, not policy — ±0.05 equivalence needs ~208
   scored queries against today's 57.

## 0. Read in this order

| Doc | What it settles |
|---|---|
| [`MISSION.md`](MISSION.md) | What the project is *for*. Outranks every other doc on direction. |
| [`context-provisioning/PREAMBLE.md`](context-provisioning/PREAMBLE.md) | Context Provisioning — the meta-design and its axes/guardrails. |
| [`context-provisioning/FINDINGS.md`](context-provisioning/FINDINGS.md) | Every measurement, including the ones that overturned earlier conclusions. §0–§0.5 are the corrections log; read them before trusting anything older. |
| [`DECISIONS.md`](DECISIONS.md) | Settled invariants, each paired with a guardrail test. |
| [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md) | What this work could offer the field, what it must not claim, and the prior art it has to be positioned against. |
| [`data/CORPUS-ROADMAP.md`](data/CORPUS-ROADMAP.md) | What the corpora still need. |
| [`WORKPLAN.md`](WORKPLAN.md) | §4/§5 broken into landable increments, each with its off-switch and must-not-help column. |
| [`FINDINGS §0.7`](context-provisioning/FINDINGS.md) | **Read before repeating the "30% of the tokens" claim.** It is measured at answer level there, and 30% is not where parity is. |
| [`FINDINGS §0.8`](context-provisioning/FINDINGS.md) | **Read before repeating the unification premise.** Its cost side is measured; the benefit side needs the run below. |
| [`UNIFICATION-RUNBOOK.md`](context-provisioning/UNIFICATION-RUNBOOK.md) | The pre-registered live experiment for the unification claim: prerequisites, ~120 calls, and what each outcome means, decided in advance. |
| ~~`reports/THESIS.md`~~ | The original thesis — **not in this repository.** `git log --all -- reports` is empty, so it has never been committed; it exists only on the original author's machine. Treat its conclusions as superseded by FINDINGS §0 regardless, and **do not publish from it unrevised.** |

**The single most important thing to internalise:** three of this project's headline
conclusions were artifacts of measurement, not findings. Each was caught by the
must-not-help guardrail — asking why a rung that *should not* have moved did. Assume the
current instruments are also wrong somewhere and keep asking.

## 1. State of the system

Recruiting domain, 2026-08-02: **18 documents, 62 queries** (57 with gold spans), 7 strata
A0–A6 (was 57 queries / 43 with spans).
**35 registered experiments**, 7 ablation groups, **162 tests**, `make lint` clean
(ruff + mypy, both invoked as `python3 -m`; see §7).

Entry points added 2026-08-02/05: `semrag compare --ci` (paired bootstrap intervals,
pooled and per bucket), `semrag answers` (answer-level evidence recall vs a budget curve),
`semrag displacement` (unified vs partitioned budget across origins), and
`semrag unification` (the same question scored on compliance rather than evidence).

Full ladder, `all-MiniLM-L6-v2`, k=10, 400w budget. **Superseded 2026-08-02 in two ways:
the chunk metric it uses has been replaced (DECISIONS 0012, so these absolute values are
not comparable to anything measured since), and the golden set has grown to 62 queries.
It is kept as the last MiniLM measurement on record, which is exactly why it must be
re-run rather than edited.** The equivalent hashing-embedder table is FINDINGS §0.6.

| Rung | chunks | mean chunk | chunk_ndcg | chunk_recall | doc nDCG | A6 doc |
|---|---|---|---|---|---|---|
| `flat` (B0) | 29 | 71.4w | 0.721 ⚠ | 0.777 ⚠ | 0.770 | 0.665 |
| `baseline` (B1) | 133 | 12.4w | 0.401 | 0.636 | 0.758 | 0.517 |
| `tree` (B2) | 217 | 24.3w | 0.413 ⚠ | 0.648 ⚠ | 0.753 | 0.422 |
| `spans_no_filter` (B3) | 133 | 12.4w | 0.401 | 0.636 | 0.758 | — |
| `role_aware` (B4) | 133 | 12.4w | 0.470 | 0.756 | 0.791 | 0.441 |
| `full_join` | 133 | 12.4w | 0.494 | 0.791 | 0.832 | 0.555 |
| **`facet_join` (B5)** | 133 | 12.4w | **0.496** | **0.797** | **0.868** | **0.966** |

⚠ = **not comparable** on chunk metrics; see §3.4. `flat` and `tree` chunk differently and
the chunk metric pays for chunk size. Within the 133-chunk family every comparison is valid.

**`facet_join` is the current best rung and should be the default.** `full_join` was the
prior recommendation and is superseded.

## 2. Where each hypothesis stands

### 2.1 Original thesis hypotheses

| Hypothesis | Verdict | Evidence |
|---|---|---|
| Spans as chunk boundaries help | **No** | `spans_no_filter` ties `baseline` *exactly* (0.401 / 0.758). Boundaries alone buy nothing; this has been true all along. |
| Path-prefixed embedding is load-bearing | **Yes at doc level, marginal at chunk level, and not uniform** | +0.063 doc / +0.009 chunk with the boost off; **−0.040 on A2 and −0.158 on A4**. The "general improvement" reading was a doc-metric artifact. |
| Role-aware retrieval beats the tree baseline | **Yes on these numbers — but see FINDINGS §0.6.** 25 of 31 role-targeted queries predicted no role at all when this was measured, so most of the "role boost" was the path prefix and the chunker. Re-measure. | Role boost per bucket: **+0.000 on A0 and A2**, +0.022 A5, +0.039 A3, +0.167 A1, +0.193 A4. Helps exactly the role-aligned strata, nothing elsewhere. |
| Multi-label / dilution (A3) | **Supported — after two reversals** | On entity-free A3, multi-label is **2.4× better** (0.4282 vs 0.1758). The whole gain comes from the *mention-derived* `Skill` role, i.e. one facet kind binding to another. |
| Query-side classification is mandatory | **Yes** | `spans_no_filter` (corpus typed, need untyped) == `baseline` exactly. |
| LLM query classifier should be adopted | **No — and the diagnosis is now in doubt.** Fixing the heuristic cues made *it* 2.7× more accurate and *also* slightly worse (FINDINGS §0.6), with no LLM in the loop. "Not accurate enough" is not the explanation. | 4.5× more accurate, loses on both metrics on every rung. Fires on 19/21 queries whose answer is "none". Abstention ships as `role_aware_llm_classifier_abstain` and is **still unmeasured**. |
| Graph join is "directionally correct and small" | **Understated** | +0.078 chunk_ndcg, +0.21 chunk_recall over `role_aware`. Second-largest effect in the stack. |
| Temporal retrieval | **Holds, unchanged** | tau 0.333 → 1.000, recall flat. Not re-examined this cycle. |
| Confidence gating / calibration | **Vacuous as built** | 5 hand-typed confidence constants. `role_conf_*` sweeps a step function over literals. |
| Stratified eval is part of the contribution | **The strongest surviving claim** | It caught all three measurement errors. |

### 2.2 Mission hypothesis (bound facets)

| Criterion | Status |
|---|---|
| Compositional query answered where similarity + metadata filtering is not | **Passed.** A6 doc nDCG 0.555 → **0.966**; 4 of 5 A6 queries at 1.000/1.000. |
| Binding distractors handled | **Passed.** `resume_liam` unranked → **rank 1**; `resume_kyle` (identical facets, unbound) demoted. |
| Multi-facet binding beats multi-label within a kind | **Supported indirectly** — the A3 gain traces entirely to a cross-kind binding. Not yet isolated as its own experiment. |
| Gains on compositional strata, nothing on the guardrail | **Passed.** A6 +0.024 chunk / +0.411 doc; **+0.000 on every one of A0–A5.** |

### 2.3 Context Provisioning hypotheses

| ID | Claim | Verdict |
|---|---|---|
| **CP-H0** | Fit determines context quality | **Reformulated.** Utilization is 30% and *flat* across fit; usage is need-bounded, not supply-bounded. Fit predicts whether needed provisions are *present within budget*, not how much is consumed. `chunk_prec` ≈ 0.10 corroborates the 70% dead weight against ground truth. |
| **CP-H1** | Typed admission beats similarity | **Supported, passes both columns.** See §2.1. Reversed once by a saturated metric — read FINDINGS §0 before re-litigating. |
| **CP-H2** | Typing the *need* is load-bearing | **Supported.** Cleanest result in the project. |
| **CP-H3** | Authority separation | **Unmeasurable.** Base rate 13.2% of admitted provisions carry directive mood, but the synthetic C5 probe scores **0/10 in both conditions** — the floor is already zero. Needs a harder probe before any authority work. |
| **CP-H4** | Budget knee exists | **Strongly supported.** Marginal return collapses to 0.000/100w past ~150w; ceiling reached at 144w against 311w uncapped. |
| **CP-H5** | Layout is an independent variable | **Supported.** 13/13 identical doc sets, tau 0.333 → 1.000, nDCG 0.896 → 0.657. |
| **CP-H6** | Cross-origin redundancy | **Not supported retrieval-side** (0.84% of words recoverable, and the candidates were distinct facts). The cross-origin half is **untested** and needs ledger origins first. |
| **CP-H7** | Latitude × model class | **Untested.** Needs two model classes and a downstream answer eval. |

## 3. Experiment harness improvements

Four changes to how this project measures, three of which changed conclusions.

### 3.1 Multi-label annotation (DECISIONS 0009)

Every matching rule emits its own leaf-width span, so a chunk can carry several roles;
a role can also be *demonstrated* by an entity mention (`mention_role`/`mention_dimension`)
rather than only *declared* by lexical rules. Spans deliberately **overlap rather than
tile** — tiling would split leaves into more single-role chunks, the opposite of the intent.

**Why it mattered:** before this, the annotator returned one argmax tag per leaf, so **no
chunk in any corpus ever carried more than one role.** Multi-vector-per-role emitted one
vector per chunk, A3 contained no multi-role chunks, and `role_single` could not differ
from `role_aware`. The central data-model claim was unexercised, not unsupported.
Off-switches: `role_single_label`, `role_no_mentions`. Reported as `roles/chunk` and
`multirole%` so a run cannot silently claim the design while emitting one vector per chunk.

### 3.2 Chunk-level relevance (DECISIONS 0010)

`relevant_texts` gold spans resolve to offsets at scoring time; ranked **chunks** are
scored against them — `chunk_ndcg`, `chunk_recall`, `chunk_precision`, per query and per
bucket.

**Why it mattered:** doc-level nDCG over 14 documents at ~0.98 recall is saturated. It
reversed the sign of the central attribution — the role boost measured −0.012 doc /
**+0.086 chunk**. A metric below the granularity of its hypothesis does not return a weak
result, it returns a confident wrong one.

### 3.3 Bound facets (DECISIONS 0011)

`FacetBundle` + `bundles`/`bundle_facets` + `CompositionJoin` + the `facet_join` rung.
`bound_with` compiles to an `EXISTS` against the **same `bundle_id`** — that is the
binding. `per_group` aggregates within a group and takes the largest ("at a single
employer"). Soft over hard survives: composition **outranks, never drops**, and every
demotion carries `cause="composition"`.

### 3.4 ~~⚠ Known defect~~ FIXED 2026-08-02: the chunk metric rewarded large chunks

**Closed by DECISIONS 0012.** Relevance is now graded by the share of the retrieved chunk
that is gold evidence, recall requires a gold span to be at least half covered, and the
old binary grading survives as `SEMRAG_CHUNK_METRIC=overlap` with both reported side by
side. On the hashing embedder `flat` goes from leading the ladder on chunk_ndcg (0.580) to
last (0.048), which is what its doc-level standing said all along. Every table now prints
`chunk_words`. **Absolute chunk values dropped for every rung and are not comparable to
anything above this line.** The description of the defect is kept below because it is the
clearest statement of what the instrument was doing wrong.



`chunk_relevance` marks a chunk relevant if it **overlaps** a gold span, so a 71-word
chunk earns credit far more easily than a 12-word one. `flat` scores chunk_ndcg 0.721 on
29 chunks of 71.4w against `facet_join`'s 0.496 on 133 chunks of 12.4w. The word budget
does not fix it.

**Valid:** comparisons within one chunker (the whole 133-chunk family).
**Invalid:** reading chunk metrics across chunkers. Any table mixing them must print mean
chunk size beside chunk_ndcg. **Fix is §4 item 1.**

### 3.5 Golden-data invariants now enforced by tests

Span uniqueness (`str.find` silently takes the first match), one gold span per
(query, doc) except `aggregative: true`, every bucket has chunk ground truth, ≥5 A3
queries are entity-free, and `Summary` is never assigned in recruiting — that last one is
what keeps A0 a valid guardrail, and it is fragile by construction (see §5).

## 4. Next improvements, ordered

| # | Work | Why now | Size |
|---|---|---|---|
| ~~1~~ | ~~Fix the chunk metric~~ | **Done 2026-08-02** (DECISIONS 0012). Owes a MiniLM re-baseline. | S |
| ~~2~~ | ~~Bundle store as a candidate source~~ | **Done 2026-08-02.** `facet_join` recalls; off-switch `facet_join_no_recall`. Inert at k=10 on this corpus, fires at k=2 — whether it reaches the 0.832 A6 query is a MiniLM question. | M |
| **3** | **Abstention in the query classifier** | **Code done 2026-08-02, unmeasured** — no `OPENROUTER_KEY` here. Run `semrag ablate classifier`. Recovers +0.070 of the −0.084 loss, in prediction. | S |
| ~~4~~ | ~~More entity-free A3 queries~~ | **Done 2026-08-02.** n=5 → n=10, all with gold spans. |  S |
| ~~5~~ | ~~A1 gold-span coverage~~ | **Done 2026-08-02.** 7 of 7. A1 was reporting 0.000 for every rung because it was unmeasured, and it is where the role boost shows best (FINDINGS §0.6). | S |
| **2a** | **Recall reaches the window over a three-value range of `k`** — it fires at k=2 and every recalled provision is then cut by the top-k; it delivers at k=3–5; the pool already holds everything at k≥6 | Found on 2026-08-05 while attributing ledger causes. "Fires in the audit, delivers nothing" reads as a working feature, which is how it was first reported. Either recall should be exempt from the cut (its own slot) or the rung should say plainly that it needs a narrow `k`. | S |
| **4a** | **Annotation-side cue morphology** — the query-cue defect fixed on 2026-08-02 has a twin in the annotation rules: `improved` does not match "improving", `built` does not match "rebuilt", `responsib`/`remediat`/`misconfigur` matched nothing until this increment | Found while authoring A3 gold spans: `resume_bob`'s "rebuilt the patient portal in React … improving Lighthouse accessibility score" is tagged Skill but never Evidence, so a genuinely multi-role leaf is invisible to A3. Unlike the query fix this changes the **index**, so it moves every rung and needs its own before/after. | S |
| **6** | **Isolate multi-facet binding vs multi-label-within-a-kind** | MISSION §3's prediction is only supported indirectly. Needs its own ablation. | M |
| **7** | **Corpus scale — and query count** | ~1,400 words is smaller than one real context window; the budget knee, redundancy rate and `chunk_prec` are partly measurements of the corpus. **Now also the binding constraint on the token-efficiency claim:** an equivalence interval of ±0.05 needs ~208 scored queries (FINDINGS §0.7) against today's 57. Queries are the cheaper half — author them first. | L |
| **8** | **Confidence calibration** — replace the 5 hand-typed constants | Until then `role_conf_*` and any ECE work measure literals in a Python file. | M |
| **9** | **Agentic-tool rung** — give a model the bundle store as a query tool, let it answer A6 | The dominant industry answer to compositional queries is agentic text-to-SQL/Cypher. `CompositionJoin` has to beat it on quality, cost, latency or variance, and that argument is currently implicit. See [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md) §4. | M |

## 5. Where Context Provisioning needs picking up

CP is the meta-design ([`PREAMBLE.md`](context-provisioning/PREAMBLE.md)); its instrument
inventory is §6 there. Current state and the next move for each:

| Instrument | State | Next move |
|---|---|---|
| Provision ledger | **In `src` as of 2026-08-05**, with `origin`, `authority`, `stability`, and causes that name the responsible policy. Three origins real: `retrieved`, `authored`, `derived`. | `tool` and `history` still have no source in this repo. The next move is **not** more origins — it is an answer eval that can see behavioural compliance, without which the cross-origin question is only half measurable (FINDINGS §0.8). |
| Utilization trace | Prototype — self-reported by the answering model | Upgrade to counterfactual (drop a provision, re-answer, diff). Needs a sampling design; costs `|admitted|` calls per need. |
| Granularity-matched scoring | New, and **defective** | §4 item 1. |
| Fit matrix | Partial — aggregates, not a matrix | Separate "need mistyped" from "material absent"; they have opposite fixes. |
| Budget accounting | Partial — curve exists, no eviction policy | Only truncation has been measured. Build one real policy (role fit × authority × stability) to compare against. |
| Redundancy map | Same-origin measured, answer was **no** | Deprioritised. Revisit only after ledger origins. |
| Authority log | Prototype, blocked on a floor effect | Build a **harder C5 probe** (subtler phrasing, earlier position, plausible authorship) before any authority field work. |
| Counterfactual replay | Complete | Keep every new policy entering through it. |

**CP strata gaps:** C5 is synthetic (the probe injects its own directive); **C6 does not
exist at all** — no corpus is large enough for a task to cross a compaction boundary.

**The CP lab** ([`notebooks/context_provisioning_lab.ipynb`](notebooks/context_provisioning_lab.ipynb))
runs online by default: real embeddings, live OpenRouter, disk-cached in `.llm-cache/`.
`OFFLINE = True` gives a zero-cost smoke run. `PROBE_N` caps live-call volume — the
account is low-credit, so raise it deliberately.

## 6. Working rules for whoever picks this up

1. **Every new policy declares where it must help and where it must not**, and ships gold
   spans for both. Three buckets were invisible to the chunk metric until 2026-07-26 and
   that cost two wrong conclusions.
2. **Every policy ships an off-switch** the ablation harness can flip. This is why
   `role_single_label`, `role_no_mentions` and `facet_join` exist.
3. **Standoff over immutable source.** Facets and bundles are annotations addressed by
   offset; nothing rewrites text.
4. **Closed facet kinds, open values.** Kinds stay closed per domain — that is what makes
   need decomposition possible.
5. **Soft over hard; absence is unknown.** Composition multiplies the ways an extractor
   can fail. A missing duration must degrade to unknown, never to exclusion.
6. **A0 is a guardrail only by accident.** "overview"/"who is" fire the `Summary` *query*
   rule; the `Summary` *annotation* rule never fires because it keys on a word that only
   appears in headings. `test_summary_tag_is_never_assigned_in_recruiting` fails loudly if
   that changes — relabel the A0 queries before "fixing" the rule.
7. **Re-baseline after any corpus edit** and diff against FINDINGS. Adding four documents
   moved every bucket.

## 7. Environment

**The one hazard both environments share:** more than one `semrag` can be importable, and
the wrong one wins silently. On the workstation it is conda base's editable install
pointing at an **older checkout** (`~/projects/kythwell/semantic-rag`); in a container it
is a tool installed into a different interpreter. `make bootstrap` now asserts the import
resolves inside the current checkout, but before trusting any run by hand:
`python -c "import semrag; print(semrag.__file__)"`.

**Workstation.** Run everything through
`/home/will/projects/thinke/semantic-rag/.venv/bin/{pytest,semrag,ruff,mypy}`. This is the
only environment that currently produces publishable numbers, because it is the only one
with `all-MiniLM-L6-v2`.

**Remote container (Claude Code on the web).** `make bootstrap` — or the SessionStart hook
at [`.claude/hooks/session-start.sh`](.claude/hooks/session-start.sh), which runs the same
script — installs the `dev` extra and verifies the import. Two limits, both hard:

- **`huggingface.co` is blocked by the egress policy** (the proxy answers 403 to CONNECT),
  so `all-MiniLM-L6-v2` cannot be downloaded and runs fall back to the deterministic
  hashing embedder (T003). Those numbers are a *different measurement*, not a noisier one
  — never diff them against §1. Allowing the host in the environment's network policy is
  the one-line fix; `SEMRAG_INSTALL_ST=1 make bootstrap` then installs torch.
- **No `OPENROUTER_KEY`**, so every `*_llm` rung, the LLM classifier and the CP lab are
  unrunnable. Their offline tests still run.

**Invoke tools as `python3 -m <tool>`, never bare.** A bare `mypy src` here resolved to an
interpreter without the project's dependencies and reported 48 phantom import errors
against a clean tree; bare `pytest` reported 14 collection errors on a suite that passes.
`make lint` / `make test` / `make bootstrap` do this correctly — prefer them.

- `make lint` / `make test` / `semrag compare` / `semrag ablate <group>` are the entry
  points. Groups: `roles`, `multilabel`, `confidence`, `join`, `reinforce`, `composition`.
- Linter versions are upper-bounded in `pyproject.toml` on purpose: an unpinned linter
  turns a clean tree red on a tool upgrade. `notebooks/` is excluded from ruff (lab
  records, not shipped code).
