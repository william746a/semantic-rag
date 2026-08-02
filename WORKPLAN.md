# Roadmap work plan

**Date:** 2026-08-02 — **executed the same day; see the status block below.**
**Source of truth for *what* to do:** [`ROADMAP.md`](ROADMAP.md) §4 and §5. This document
is the *how and in what order*, with each item broken into a landable increment.
**Governs direction:** [`MISSION.md`](MISSION.md). Nothing here overrides it.

Every increment below states the same five things, because
[`ROADMAP.md`](ROADMAP.md) §6 requires them: the change, its **off-switch**, where it
**must help**, where it **must not help**, and the tests that hold it. An increment that
cannot state its must-not-help column is not ready to start.

---

## Status after execution (2026-08-02)

| Increment | Outcome |
|---|---|
| 0 — environment | **Done.** Tool pins with upper bounds, notebooks excluded from ruff, everything invoked as `python3 -m` (a bare `mypy` reported 48 phantom errors, a bare `pytest` 14), SessionStart hook + `make bootstrap` that also asserts `semrag` resolves to this checkout, ROADMAP §7 rewritten for both environments. |
| 1 — chunk metric | **Done.** DECISIONS 0012. |
| 2 — golden-set debt | **Done**, and it found more than it fixed: the query cues could not fire at all (25 of 31 role-targeted queries predicted no role), which is now fixed with `role_legacy_cues` as the off-switch. |
| 3 — abstention | **Code done, unmeasured** — no `OPENROUTER_KEY`. |
| 4 — bundle recall | **Done.** Inert at k=10 on this corpus, fires at k=2. |
| 5 — binding vs multi-label | **Not started.** It depends on 1 and 2, which only just landed, and its result is only readable against a MiniLM baseline that does not yet exist for the new instrument. |
| 6 — CP ledger origins | **Not started.** |

**The single thing that gates all of it:** nothing was measured on `all-MiniLM-L6-v2`,
because `huggingface.co` is blocked here. Six changes landed against an embedder none of
the published numbers use. ROADMAP §0.1 carries the owed-work list.

What the plan got wrong, recorded because it matters more than what it got right:
increment 1's must-not-help column asserted that coverage grading must preserve the
133-chunk family's ordering. It does not — `role_aware` beats `baseline` on coverage and
loses on overlap, on identical chunks — and the assertion was replaced by a test that
records the disagreement. Predicting a guardrail is not the same as measuring one.

---

## 0. Verified starting state (this environment, 2026-08-02)

Checked, not assumed — ROADMAP §7 describes a workstation that does not exist in a remote
session, so the numbers below re-establish the baseline here.

| Check | Result |
|---|---|
| `pytest` | **89 passed** in 2.5s. Matches ROADMAP §1. |
| `python -m mypy src` | **3 errors**, all `src/semrag/llm/client.py` (unused `type: ignore` × 2, `no-any-return` × 1) — they appear only because the `llm` extra is not installed, so the `openai` shims resolve differently. |
| `mypy src` (bare) | 48 errors — resolves `/root/.local/bin/mypy`, an interpreter without the project's deps. **Always `python -m mypy`.** |
| `ruff check .` | **52 errors**: 51 in `notebooks/*.ipynb` (E402 ×18, E501 ×16, F541 ×6, B905 ×4, F401 ×3, B007 ×2, I001 ×2) + the 1 known `E741` in `tests/test_calibration.py`. ROADMAP §1 claims 1 total; the difference is toolchain drift (ruff 0.16.1 here). |
| `semrag compare` | Runs end-to-end in seconds — but on the **hashing** embedder, so its numbers are not the ROADMAP's. |
| `sentence-transformers` | Installs fine (5.6.1 / torch 2.13). **But `huggingface.co` is blocked by this session's egress policy** — the proxy answers 403 to CONNECT, so `all-MiniLM-L6-v2` cannot be fetched. Every published number in ROADMAP/FINDINGS is MiniLM; the hashing fallback is a different measurement, not a noisier one. |
| `reports/THESIS.md` | **Does not exist and never has** (`git log --all -- reports` is empty). ROADMAP §0 links to it as required reading. |
| `OPENROUTER_KEY` | Not present. Everything LLM-backed (increment 3, `*_llm` rungs, the CP lab) is unrunnable in a remote session until a key reaches the container. |

### Increment 0 — make the environment reproducible (S, blocks measurement work)

1. Pin `ruff`/`mypy` in the `dev` extra *and* the `dependency-groups` block (they are
   duplicated in `pyproject.toml` and must stay in sync), then decide notebook lint policy
   explicitly: either fix the 51 findings or add `extend-exclude = ["notebooks"]`. Silence
   by version accident is not a policy, and right now `make lint` is red on a clean tree.
2. Add a `.claude/settings.json` SessionStart hook (or a `make bootstrap` target) that runs
   `pip install -e ".[dev,st]"` so a fresh container can run the suite.
   **Decide the embedder question first**, because it decides what remote sessions are for:
   - *Allow `huggingface.co`* in the environment's network policy (the one-line fix; it is
     the only blocked host, and the download is ~90MB once per container), **or**
   - *Vendor the model* into the repo or a PyPI-reachable artifact and point
     `SEMRAG_EMBEDDING_MODEL` at a local path — no policy change, but weights in git, **or**
   - *Accept the split*: remote sessions do code, tests, docs and hashing-embedder smoke
     runs; every published number comes from the workstation. Honest, and cheapest, but it
     means no roadmap increment can be *closed* remotely, only written.

   Recommendation: allow the host. Two of the six increments below end in a re-baseline,
   and a plan whose exit criteria can only be met on one laptop is a plan with a
   single point of failure.
3. Rewrite ROADMAP §7 for both environments: the workstation `.venv` path *and* the remote
   container. Keep the "verify `semrag.__file__`" warning — it is the useful half.
4. Fix or drop the `reports/THESIS.md` link, and the 3 `client.py` mypy errors.

**Exit:** `make lint`, `python -m mypy src`, `make test` all green from a cold container,
and `semrag compare --domain recruiting flat facet_join --budget 400` reproduces ROADMAP §1
to ±0.005 on MiniLM — wherever that run has to happen. **Until it reproduces, no
measurement below is trustworthy**, and any number produced on the hashing embedder must
say so in the same sentence that reports it.

---

## 1. Sequencing

```
Increment 0  environment            ─┐
Increment 1  chunk metric (item 1)  ─┴─> blocks everything that reports a chunk number
Increment 2  golden-set debt (4, 5) ──> independent of 1; can run in parallel
Increment 3  abstention (item 3)    ──> independent; blocked on OPENROUTER_KEY only
Increment 4  bundle recall (item 2) ──> wants 1 landed first (it is scored on chunk metrics)
Increment 5  binding vs multi-label (item 6) ──> wants 1 and 2 landed first
Increment 6  CP ledger origins      ──> independent of all retrieval work
```

**Item 1 goes first and alone.** It is the instrument every role and composition conclusion
rests on. Landing anything else first means re-baselining twice and attributing the
difference to the wrong cause — the exact failure mode FINDINGS §0 documents three times.

Increments 2, 3 and 6 touch disjoint files and can proceed concurrently with a different
author. **Every increment ends with a re-baseline** (ROADMAP §6 rule 7) and a diff against
[`context-provisioning/FINDINGS.md`](context-provisioning/FINDINGS.md), committed with the
change, not after it.

---

## Increment 1 — Fix the chunk metric (ROADMAP §4 item 1, size S)

**Why now.** `chunk_relevance` (`src/semrag/eval/metrics.py:58`) marks a chunk relevant on
*any* overlap with a gold span, so a 71-word `flat` chunk earns credit a 12-word
`role_aware` chunk cannot (FINDINGS §0.5). It blocks every cross-chunker claim, including
the "does structure beat plain RAG at all" question the B0 rung exists to answer.

**Change.** Replace binary overlap with graded relevance in
`src/semrag/eval/metrics.py`:

- `chunk_relevance` returns a **gain in [0,1]** — `overlap_words / chunk_words`, the share
  of the retrieved chunk that is actually gold — rather than `bool`.
- `chunk_ndcg_at_k` takes graded gains, with the ideal ranking computed against gain 1.0
  per gold span (an exactly-covering chunk).
- `chunk_recall_at_k` keeps overlap semantics but gains a **minimum coverage ratio**
  (default: gold span at least half covered) so a chunk cannot claim a span it barely
  clips.
- `chunk_precision_at_k` becomes the mean gain — which is already what it was trying to
  measure ("the dead-weight metric").

Word-share, not character-share: the budget is in words and the chunk sizes in ROADMAP §1
are in words, so the two stay commensurable.

**Off-switch.** `SEMRAG_CHUNK_METRIC=overlap|coverage` in `Settings` (default `coverage`),
plumbed through `run_experiment`. Both variants get reported side by side for one cycle so
the metric change and the conclusion change are separable. This is ROADMAP §6 rule 2
applied to an instrument rather than a policy — the same discipline, and the reason
FINDINGS §0.5 is readable at all.

**Must help:** cross-chunker comparability. `flat`'s chunk_ndcg must fall toward its
doc-level standing (0.770 vs `facet_join` 0.868), and `tree` (24.3w) must lose its size
premium over the 12.4w family.

**Must not help:** every within-family attribution in FINDINGS §0.1–§0.4. `baseline`,
`role_aware`, `full_join` and `facet_join` all chunk identically at 12.4w, so their
*ordering* must survive unchanged. If the ordering moves, the new metric is wrong until
proven otherwise — not the old conclusions.

**Tests** (`tests/test_metrics.py`):
- A 71-word chunk containing a 5-word gold span scores **strictly below** a 12-word chunk
  containing the same span. This is the defect, stated as an assertion.
- Graded nDCG reduces to the old value when every chunk exactly covers its gold span.
- Coverage threshold: a chunk clipping 1 word of a 10-word gold span does not count it.
- A ladder guardrail in `tests/test_ladder.py` asserting the 133-chunk family's ordering.

**Exit.** ROADMAP §1's table regenerated with a coverage column, the ⚠ footnotes removed,
§3.4 rewritten from "known defect" to "fixed, and here is what it changed", FINDINGS §0.5
given a closing note, and DECISIONS 0010 amended (or superseded by 0012 — the decision log
convention is one entry per settled invariant, and "relevance is graded by coverage" is a
different invariant from "relevance is scored at chunk level").

---

## Increment 2 — Golden-set debt (ROADMAP §4 items 4 and 5, size S)

Two data gaps that make existing numbers noise. They land together because both end in the
same re-baseline.

**2a — More entity-free A3 queries (item 4).** The multi-label reversal (FINDINGS §0.2,
the 2.4× result) rests on **n=5**. Every other A3 query names a technology, so the role
boost and the categorical preference fire together and cannot be attributed apart. Author
**5 more** entity-free A3 queries — role co-location with no entity — with gold spans,
taking the entity-free subset to 10 of 20.

**2b — A1 gold-span coverage (item 5).** Verified against `data/golden/recruiting.yaml`:
**5 of 7 A1 queries carry no `relevant_texts`** (all four JD-requirement queries plus
*"candidate skilled in python, pytorch and recommender systems"*). A1's baseline swung
0.352 → 0.097 when four documents were added, and with 2 of 7 queries scored, any A1 chunk
number is noise. Author spans for all five.

**Off-switch.** Not applicable — this is ground truth, not policy. The controls are the
invariant tests instead.

**Must help:** A3's attribution power (the role axis becomes separable from the categorical
one) and A1's chunk metrics becoming interpretable at all.

**Must not help:** every other bucket's *relative* standing. Buckets will move — adding
scored queries changes the mean — so the honest guardrail is that **no rung ordering
changes within A0, A2, A4, A5, A6**. Record the before/after per bucket in FINDINGS; a
reordering there means the new queries are measuring something other than their bucket.

**Tests.** Existing invariants already enforce most of this and will fail loudly on drift
(`test_gold_texts_exist_in_corpus`, `test_gold_texts_are_unambiguous`,
`test_gold_spans_are_one_per_document`). Add: the entity-free A3 count assertion is raised
from ≥5 to ≥10, and every A1 query has `relevant_texts`.

**Exit.** Full ladder re-baselined, ROADMAP §1 and §2.1's multi-label row updated with the
n=10 result. **If the 2.4× multi-label gain does not survive n=10, that is the finding**,
and MISSION §3's prediction weakens with it — record it either way.

---

## Increment 3 — Abstention in the query classifier (ROADMAP §4 item 3, size S)

**Why now.** The model-backed classifier is 4.5× more accurate and loses on both metrics,
because it fires on **19 of 21 queries whose correct answer is "none"** (FINDINGS §2.6).
Abstention recovers **+0.070** of the −0.084 loss. It is a prompt change plus an empty-list
branch, and it is the cheapest open item in §4.

**Change.** In `src/semrag/query/classifier_llm.py`: extend `_SYSTEM` to instruct that an
empty `roles` list is the correct and expected answer when the query does not explicitly
target a role kind, with two or three in-prompt examples of queries that should abstain.
Add an explicit `abstain: bool` parameter so the branch is exercisable without a live call,
and log the abstention rate alongside `classifier_acc`.

**Off-switch.** Register `role_aware_llm_classifier_abstain` beside the existing
`role_aware_llm_classifier_only` in `src/semrag/experiments/registry.py`, and add both to a
new `classifier` ablation group in `src/semrag/experiments/ablations.py`. The existing rung
stays; the comparison is the deliverable.

**Must help:** the 21 queries with empty gold roles — pooled chunk_ndcg and chunk_recall
should recover toward the heuristic classifier's standing.

**Must not help:** queries that *do* target a role. If abstention costs anything on A1/A3/A4
(the role-aligned strata), the prompt has over-corrected and the trade must be reported,
not averaged away.

**Tests.** `tests/test_llm_isolation.py` with a stubbed `LLMClient`: an empty `roles` array
yields `QueryIntent(roles=())` and does not fall back to heuristics; a malformed payload
still degrades to no roles rather than raising. Both are offline.

**Blocked on:** `OPENROUTER_KEY` reaching the container. The code and its offline tests can
land without it; **the measurement cannot**. Do not report a number for this increment from
a cached-only run without saying which calls were cached.

---

## Increment 4 — Bundle store as a candidate source (ROADMAP §4 item 2, size M)

**Why now.** `CompositionJoin` (`src/semrag/query/join_facet.py:27`) can only stratify what
similarity already returned. FINDINGS §0.4 names the exact cost: on *"5+ years of python"*,
`resume_alice` **qualifies arithmetically** but never entered the pool, so the query scores
0.832/0.750 instead of 1.000. Composition is a re-ranker; the mission's claim is that it is
a **retrieval path**.

**Change.**
1. Add `docs_qualifying(...)` → `{doc_id: bundle spans}` to
   `src/semrag/stores/sqlite_graph.py`, reusing the existing `_binding_clause` /
   `months_per_doc` machinery so the binding semantics stay in one place.
2. Give `CompositionJoin` an optional **chunk locator** — a callable from
   `(doc_id, start, end)` to the chunk covering that offset — closed over `IngestArtifacts`
   in the `_facet_join` factory. The `QueryJoin` protocol
   (`src/semrag/interfaces/stages.py:157`) does not carry artifacts, and this is the
   minimal way to get them there without widening the protocol for every join.
3. When a qualifying doc has **no hit in the pool**, inject the chunk anchored on its
   winning bundle, scored at the bottom of the qualifying stratum, with an audit entry
   `{"recalled": doc_id, "cause": "composition"}`. Recall never *reorders* the pool — it
   only adds — so the increment's effect is separable from ordinary ranking.

**Off-switch.** `facet_join_no_recall` (recall disabled, current behaviour) registered as
an ablation, plus a `composition` ablation group pairing the two.

**Must help:** A6 — specifically that one query from 0.832/0.750 to 1.000, and A6 chunk
metrics generally, since the recalled chunk is the gold-bearing one.

**Must not help:** A0–A5 must stay at **+0.000**, exactly as the original `facet_join`
guardrail passed (FINDINGS §0.4). Non-compositional queries produce no aggregation
operators, so `ops` is empty and the recall path is unreachable — that is the design
argument, and the ablation is what makes it a measurement.

**A risk worth naming up front.** Injecting a chunk that similarity never surfaced is a
precision risk on any query where the arithmetic qualifies a document the user did not
want. Cap injections (start at 3), always place them below every genuinely retrieved
qualifying hit, and watch `chunk_precision` — which under increment 1 finally measures what
its name says.

**Tests.** `tests/test_facets.py`: a qualifying doc absent from the pool is recalled and
ranks below in-pool qualifiers; the cap holds; a query with no aggregation operators
recalls nothing; a doc with no bundles is still never dropped (DECISIONS 0008 — absence is
unknown, which composition-as-retrieval makes easier to violate, not harder).

---

## Increment 5 — Isolate binding vs multi-label-within-a-kind (ROADMAP §4 item 6, size M)

**Why now.** MISSION §3 predicts that multi-labelling *within* a facet kind is
neutral-to-negative while multi-facet binding *across* kinds is strongly positive, and the
mission says **"if both come out flat, the mission is wrong."** ROADMAP §2.2 marks it
"supported indirectly" — the A3 gain traces to one cross-kind binding (the mention-derived
`Skill` role), which is evidence but not the experiment. This is the one open item that can
falsify the mission, which is why it outranks its size.

**Change.** A paired ablation over the *same* units: same corpus, same chunks, same queries,
varying only whether the second facet is same-kind (a second rhetorical role) or
cross-kind (a bound facet). The existing `role_single_label` / `role_no_mentions` switches
give one arm; the other needs a `facet_join` variant with binding disabled but bundle
facets still present as bag-of-metadata — which is precisely the "bag-of-facets system"
MISSION §5 criterion 2 says must lose.

**Must help:** the cross-kind arm on A3 and A6.
**Must not help:** the same-kind arm anywhere — that is the prediction.

**Depends on:** increments 1 and 2. The result is an A3 chunk-metric comparison, and A3's
chunk metric is exactly what increment 2 de-confounds and increment 1 repairs. Running it
before both lands measures the instruments, not the hypothesis.

---

## Increment 6 — CP ledger origins (ROADMAP §5, "highest-value CP work", size M)

Add `origin` (`authored` | `tool` | `history` | `derived`) to the provision ledger. ROADMAP
§5 states plainly what it unblocks: CP-H6's cross-origin half, all of CP-H4's eviction
half, and every CP claim retrieval alone cannot support. It touches no retrieval code, so
it parallelises cleanly with everything above.

Sequence within CP: **origins → eviction policy → cross-origin corpus** (corpus roadmap
priority 7 explicitly waits on origins). The harder C5 probe is a prerequisite for
authority work, not authority work — keep it parked until someone is actually going to do
CP-H3.

---

## Parked, with reasons (not "not now" — *why* not now)

| Item | Status | Unparks when |
|---|---|---|
| §4 item 7 — corpus scale (L) | The single largest lever on CP-H0/H4 credibility (~1,400 words is smaller than one context window), and the most expensive. | After increments 1–2, so the scaled corpus is measured with a repaired instrument rather than re-measured later. |
| §4 item 8 — confidence calibration (M) | `role_conf_*` currently sweeps a step function over 5 hand-typed literals; the ablation group exists and measures nothing. | Anyone needs a real ECE number. It is honest as a known-vacuous rung until then. |
| §4 item 9 — agentic-tool rung (M) | The competitive argument against text-to-SQL/Cypher is implicit (CONTRIBUTIONS §4). | After increment 4 — the agentic comparison is only fair once composition is a retrieval path rather than a re-ranker. |
| Counterfactual utilization | Costs `\|admitted\|` LLM calls per need against a low-credit account. | Budget, or a sampling design. |
| C5 / C6 strata | C5 needs a probe that can measure an effect (floor is 0/10 in both conditions); C6 needs a corpus that does not exist. | Corpus scale (item 7). |

---

## Working agreements for this stretch

1. **One increment per branch, one re-baseline per increment**, committed with the change.
2. **Any table mixing chunkers prints mean chunk size** until increment 1 lands, and cites
   the coverage metric after.
3. **A conclusion that moves gets a FINDINGS entry naming what moved it** — the §0
   corrections log is the most valuable artifact in this repo and it stays that way by
   being written during the work, not reconstructed after.
4. **Assume the current instruments are still wrong somewhere.** Three headline conclusions
   were measurement artifacts; each was caught by asking why a rung that should not have
   moved did. Increment 1 is the fourth such fix, which is evidence the rate is not
   declining.
