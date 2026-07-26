# semantic-rag Narrative

This file is the project story for newcomers: why semantic-rag exists, what has been
learned so far, and where the work appears to be heading. Add new timestamped entries
as subsequent improvements are identified, implemented, measured, or rejected.

For definitions of project-specific terms and metrics, see
[`GLOSSARY.md`](GLOSSARY.md).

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
