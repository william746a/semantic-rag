# semantic-rag Narrative

This file is the project story for newcomers: why semantic-rag exists, what has been
learned so far, and where the work appears to be heading. Add new timestamped entries
as subsequent improvements are identified, implemented, measured, or rejected.

For definitions of project-specific terms and metrics, see
[`GLOSSARY.md`](GLOSSARY.md).

## 2026-07-26 - Binding shipped; handoff written

[`ROADMAP.md`](ROADMAP.md) is the comprehensive handoff: current state of every
hypothesis against the baseline, the four harness changes and their known defect, the
ordered list of next improvements, and where Context Provisioning needs picking up. Start
there.

`FacetBundle` + bundle tables + `CompositionJoin` landed as DECISIONS 0011, closing the
last of the three layers the mission identified. On the A6 compositional stratum doc nDCG
goes **0.555 → 0.966**, the binding query moves the correct answer from unranked to rank 1
while demoting a distractor with identical-but-unbound facets, and **every other bucket
moves +0.000**. `facet_join` supersedes `full_join` as the recommended default.

Running the full ladder then exposed a defect in the chunk metric itself: relevance is by
*overlap*, so it rewards large chunks. `flat` scores 0.721 on 71-word chunks against
`facet_join`'s 0.496 on 12-word chunks. Within-chunker comparisons stand; cross-chunker
chunk metrics do not. That is the third instrument defect the must-not-help guardrail has
caught, and the pattern is worth naming: **every metric this project has added was wrong
in its first form.**

## 2026-07-26 - Mission restated: bound facets, not just tagged chunks

[`MISSION.md`](MISSION.md) recovers the project's founding idea and makes it the thing
everything else is judged against. The idea: a span like *"5 years of Python at Employer
X"* is simultaneously a duration, a technology, an employer, an employment episode, and
evidence — and retrieval gets more accurate when a unit carries several **typed, bound**
facets and a query is answered by *composing* over them, not by similarity to the unit as
a whole.

"Bound" is the load-bearing word. `{Python, 5 years, Employer X}` as a bag is ambiguous —
five years of what, where? The claim needs tuples, because binding is what separates a
candidate with five years of Python from one who spent five years at X and touched Python
last quarter.

Read against that, every existing piece is a partial implementation of *one facet kind*:
rhetorical roles are "what the span is doing", the entity graph is "what it is about",
temporal metadata is "when", path prefixes are "where in the document", and Context
Provisioning is how any of it reaches the window.

Three verified gaps, at three layers:

- **Corpus:** no duration is bound to a technology or employer. All 12 recruiting duration
  phrases are JD requirements or person-level aggregates; zero dates.
- **Model:** `EntityMention` has no quantity and no second-facet reference. DECISIONS 0006
  promised edges carrying "the provenance/quantitative payload" — only provenance shipped.
- **Eval:** 0 of 47 recruiting queries require a quantity or an aggregation.

**The founding example is currently unrepresentable in its own testbed.** Not unsupported
— unrepresentable. [`data/CORPUS-ROADMAP.md`](data/CORPUS-ROADMAP.md) sequences the fix.

The mission also makes a falsifiable prediction that explains a past negative result:
multi-label annotation came out a wash because we multi-labelled along a *single* facet
kind, where two roles compete for the same soft boost. Facets of different kinds should
intersect rather than blur. If both come out flat, the mission is wrong.

## 2026-07-26 - Context Provisioning, and two machinery defects it exposed

`context-provisioning/` is now the meta-design layer for this project: the discipline of
deciding what enters a model's context, in what form, order and authority, under a
budget, with a recorded reason for every admission and exclusion. Retrieval is one
supplier of context; the same rules are meant to govern authored instruction, tool
output, and turn history. See [`context-provisioning/PREAMBLE.md`](context-provisioning/PREAMBLE.md)
for the hypothesis and axes, [`FINDINGS.md`](context-provisioning/FINDINGS.md) for
measurements, and [`notebooks/context_provisioning_lab.ipynb`](notebooks/context_provisioning_lab.ipynb).

Applying its must-not-help guardrail to our own results found two defects that had been
invisible since the beginning, both now fixed:

- **The annotator was single-label** (DECISIONS 0009). One argmax tag per structural
  leaf meant no chunk ever carried more than one role. Multi-vector-per-role was
  emitting one vector per chunk, A3 contained no multi-role chunks, and `role_single`
  could not differ from `role_aware`. The central data-model claim was unexercised
  rather than unsupported. Annotation is now multi-label, and a role can be
  *demonstrated* by an entity mention rather than only *declared* by lexical rules.
- **Relevance was scored only at doc level** (DECISIONS 0010). Over 14 documents at
  ~0.98 recall that metric is saturated. Scoring the ranked chunks against gold evidence
  spans reverses the attribution: the query-side role boost is worth +0.086 chunk_ndcg
  and the path prefix +0.009 — the opposite of what doc-level nDCG reported.

The uncomfortable lesson is methodological: **two of three headline conclusions were
artifacts of a metric that could not resolve the phenomenon.** A metric below the
granularity of its hypothesis does not return a weak result, it returns a confident
wrong one. `reports/THESIS.md` now carries a correction notice.

What survives and strengthens: `full_join` is the best rung on both metrics and every
bucket (+0.078 chunk_ndcg, +0.21 chunk_recall over `role_aware`) — the graph join is the
largest real effect in the stack. What is newly negative: multi-label annotation, once
possible, retrieves *worse* than single-label (0.4552 vs 0.4875); query routing is worth
exactly zero; the model-backed query classifier loses on both metrics because it answers
"which roles?" on 19 of the 21 queries whose answer is "none".

Blocking next step is data, not code: chunk metrics cover 12 of 47 queries, and A0, A2
and A5 have no gold evidence spans at all.

## 2026-07-09 11:40 AM UTC-4 - Gap-closing eval expansion

Expanded the eval surface to support a thesis-quality assessment of chunking,
embedding, tagging, and graph/temporal strategies:

- Confidence calibration helpers (`semrag.eval.calibration`) plus a `confidence`
  ablation group sweeping chunker `min_confidence`.
- First-class mixed OpenRouter experiments: `role_aware_llm_classifier_only`,
  `role_aware_llm_annotator_only`, `full_join_llm_classifier_only`.
- Harder recruiting golden queries for A2 (categorical/alias/gate), A3
  (role-dilution), and A5 (JD–resume relational); incidents coverage for DNS/cert/disk.
- Broader reinforce-threshold sweep registrations and offline ablation tests.
- Working thesis: [`reports/THESIS.md`](reports/THESIS.md).
- Hands-on hypothesis lab: [`notebooks/hypothesis_lab.ipynb`](notebooks/hypothesis_lab.ipynb).

## 2026-07-09 10:51 AM UTC-4 - Initial Performance Synthesis

semantic-rag is exploring whether RAG can improve by retrieving not just text that is
semantically similar, but text that plays the right role in answering a question.
Most RAG systems treat documents as bags of chunks and retrieve whichever chunks are
closest to the query in embedding space. That works for broad topical search, but it
struggles when the user is asking for a particular kind of evidence: requirements,
caveats, skills, proof of experience, chronological evolution, or non-duplicative
context.

The core idea is to preserve the original document text, annotate spans with semantic
roles, and retrieve over those roles without duplicating or rewriting the source. A
resume line, for example, can be simultaneously a list item, evidence of impact, a
skill signal, and a categorical fact about a domain or employer. The system keeps
those dimensions separate so retrieval can use them differently.

Current novelty is not just better chunking. The project is testing several distinct
retrieval improvements:

- Role-aware retrieval: retrieves chunks based on what the passage is doing, such as
  evidence, skill, requirement, or caveat.
- Multi-vector-per-role indexing: stores one text chunk once, but embeds it through
  multiple role-specific views.
- Path-prefixed embeddings: includes structural and semantic context in the embedding,
  so a nested passage is represented with its surrounding meaning.
- Query-side role classification: classifies the user's query into the same semantic
  roles used at indexing time.
- Graph-backed categorical retrieval: handles entities like technologies, employers,
  domains, and job requirements through a property graph instead of forcing them into
  the text chunker.
- Unknown-aware gate/preference joins: avoids silently filtering out relevant results
  just because an extractor failed to find a fact.
- Temporal retrieval: retrieves and orders evidence chronologically while reducing
  duplicate context.

The early results suggest these methods add value, but only in the right situations.
That is an important finding: semantic-rag is becoming a routed retrieval system, not
a claim that one complex retriever is universally better. Use the simplest retriever
for simple overview questions, role-aware retrieval for role-targeted questions,
graph retrieval for categorical or relational questions, and temporal retrieval for
history/evolution questions.

Observed gains so far:

- Role-aware retrieval beats the tree baseline on role-aligned queries, especially
  where one chunk contains multiple overlapping signals.
- Path-prefixing appears load-bearing; removing it costs meaningful nDCG.
- OpenRouter-backed query classification is much better than the heuristic classifier,
  though full LLM annotation still needs calibration.
- Graph join adds small but aligned improvements on categorical and relational buckets.
- Temporal retrieval preserves recall while improving chronological order dramatically
  and reducing redundancy.

The main lesson is that RAG performance can improve by modeling the shape of the
information need, not just by changing embedding models or chunk sizes. The evaluation
design is also part of the contribution: it breaks queries into buckets where each
method should or should not help, instead of relying only on pooled metrics that can
hide the real effect.

Next opportunities:

- Improve annotation confidence calibration.
- Isolate the LLM classifier from the LLM annotator.
- Expand the golden set with harder graph and role-dilution cases.
- Tune temporal redundancy thresholds.
- Continue testing whether query routing outperforms a single global retriever choice.

If these continue to move in the expected direction, semantic-rag has a strong path
toward a more adaptive RAG system that retrieves the right kind of context, not just
nearby text.
