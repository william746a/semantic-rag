"""Baseline-ladder (B0-B2) stage tests + golden schema v2 + role metrics."""

from __future__ import annotations

from semrag.domains import get_domain
from semrag.eval import metrics
from semrag.eval.loader import load_golden
from semrag.model import Document, IngestArtifacts
from semrag.stages.chunker_flat import FlatChunker
from semrag.stages.chunker_tree import TreeChunker
from semrag.stages.parser_markdown import MarkdownParser

SAMPLE = (
    "# Resume\n\n## Experience\n\n- built the ledger in Python\n- reduced latency 40%\n\n"
    "## Skills\n\n- proficient in Python and Go\n"
)


def _doc() -> Document:
    return MarkdownParser().parse("d1", SAMPLE, doc_type="recruiting")


# --- B0: flat chunker -----------------------------------------------------------


def test_flat_chunker_offsets_reference_source() -> None:
    doc = MarkdownParser().parse("d1", "one two three four five six seven eight", "recruiting")
    chunks = FlatChunker(window_words=3, overlap_words=1).chunk(doc, [])
    assert chunks
    for c in chunks:
        text = doc.text_of(c.text_ref)
        assert text and text == text.strip()
        assert c.structural_path == () and c.rhetorical_roles == ()
    # Windows overlap by one word and cover the full text.
    assert doc.text_of(chunks[0].text_ref) == "one two three"
    assert doc.text_of(chunks[1].text_ref) == "three four five"
    assert doc.text_of(chunks[-1].text_ref).endswith("eight")


# --- B2: tree chunker -----------------------------------------------------------


def test_tree_chunker_builds_nodes_and_parent_links() -> None:
    doc = _doc()
    chunks = TreeChunker().chunk(doc, [])
    nodes = [c for c in chunks if c.granularity == "node"]
    leaves = [c for c in chunks if c.granularity == "leaf"]
    # Title + two Sections enclose leaves -> 3 nodes; 3 list items -> 3 leaves.
    assert len(nodes) == 3
    assert len(leaves) == 3
    # Every leaf points at its nearest enclosing node (a Section, not the Title).
    node_by_id = {n.chunk_id: n for n in nodes}
    for leaf in leaves:
        assert leaf.parent_chunk_id in node_by_id
        parent = node_by_id[leaf.parent_chunk_id]
        # Node region covers the leaf.
        assert parent.text_ref.start <= leaf.text_ref.start
        assert parent.text_ref.end >= leaf.text_ref.end
    # A section node's text spans heading through its last leaf.
    experience = next(n for n in nodes if "Experience" in doc.text_of(n.text_ref))
    assert "reduced latency 40%" in doc.text_of(experience.text_ref)


def test_artifacts_children_lookup() -> None:
    doc = _doc()
    chunks = TreeChunker().chunk(doc, [])
    art = IngestArtifacts()
    art.add(doc, [], chunks)
    nodes = [c for c in chunks if c.granularity == "node"]
    expanded = {child.chunk_id for n in nodes for child in art.children_of(n.chunk_id)}
    leaf_ids = {c.chunk_id for c in chunks if c.granularity == "leaf"}
    assert expanded == leaf_ids


# --- golden schema v2 -------------------------------------------------------------


def test_golden_v2_loads_buckets_and_roles() -> None:
    golden = load_golden("recruiting")
    buckets = {q.bucket for q in golden}
    assert {"A0", "A1", "A2", "A3", "A4", "A5"} <= buckets
    role_queries = [q for q in golden if q.gold_roles]
    assert role_queries, "expected role-targeted queries"
    allowed = set(get_domain("recruiting").rhetorical_tags)
    for q in role_queries:
        assert set(q.gold_roles) <= allowed, f"unknown gold role in {q.query!r}"
    span_queries = [q for q in golden if q.relevant_texts]
    assert span_queries, "expected span-annotated queries"


def test_gold_texts_exist_in_corpus() -> None:
    """Every relevant_texts entry must be a verbatim substring of its doc."""
    from semrag.eval.loader import load_corpus

    docs = {d.doc_id: d.source_text for d in load_corpus("recruiting")}
    for q in load_golden("recruiting"):
        for span in q.relevant_texts:
            assert span.doc_id in docs, f"{q.query!r}: unknown doc {span.doc_id!r}"
            assert span.text in docs[span.doc_id], f"{q.query!r}: text not in {span.doc_id}"


def test_gold_texts_are_unambiguous() -> None:
    """A gold text must occur EXACTLY once in its document.

    `_resolve_gold_spans` locates spans with `str.find`, which silently returns the first
    occurrence. An ambiguous substring therefore resolves to the wrong offsets and scores
    the wrong chunk as relevant, with no warning anywhere.
    """
    from semrag.eval.loader import load_corpus

    for domain in ("recruiting", "incidents"):
        docs = {d.doc_id: d.source_text for d in load_corpus(domain)}
        for q in load_golden(domain):
            for span in q.relevant_texts:
                n = docs[span.doc_id].count(span.text)
                assert n == 1, f"{q.query!r}: {span.text!r} occurs {n}x in {span.doc_id}"


def test_gold_spans_are_one_per_document_and_within_relevant_docs() -> None:
    """Minimal-proof policy: one gold span per (query, doc), and only for relevant docs.

    `chunk_ndcg` uses len(gold_spans) as the IDCG denominator. Two spans inside the same
    leaf would assume two relevant chunks where only one exists, capping the metric below
    1.0 for reasons that have nothing to do with retrieval quality.
    """
    for domain in ("recruiting", "incidents"):
        for q in load_golden(domain):
            if q.aggregative:
                # A6: the complete set of contributing spans IS the answer, so several
                # spans per document are correct here and nowhere else.
                continue
            seen: set[str] = set()
            for span in q.relevant_texts:
                assert span.doc_id not in seen, (
                    f"{q.query!r}: {span.doc_id} has more than one gold span; "
                    "minimal-proof policy is one span per document per query"
                )
                seen.add(span.doc_id)
                assert span.doc_id in q.relevant_docs, (
                    f"{q.query!r}: gold span in {span.doc_id}, which is not in relevant_docs"
                )


def test_every_bucket_has_chunk_level_ground_truth() -> None:
    """Chunk metrics decide every role question; a bucket with no gold spans is invisible
    to them. A0 in particular carries the must-not-help guardrail."""
    by_bucket: dict[str, int] = {}
    for q in load_golden("recruiting"):
        if q.bucket:
            by_bucket[q.bucket] = by_bucket.get(q.bucket, 0) + bool(q.relevant_texts)
    missing = sorted(b for b, n in by_bucket.items() if n == 0)
    assert not missing, f"buckets with no relevant_texts are invisible to chunk metrics: {missing}"


# --- role metrics ------------------------------------------------------------------


def test_role_precision_recall() -> None:
    retrieved = [("Evidence", "Skill"), ("Claim",), ("Evidence",)]
    gold = {"Evidence", "Skill"}
    assert metrics.role_precision(retrieved, gold) == 2 / 3
    assert metrics.role_recall(retrieved, gold) == 1.0
    assert metrics.role_recall([("Claim",)], gold) == 0.0
    assert metrics.role_precision([], gold) == 0.0


def test_classifier_accuracy_jaccard() -> None:
    assert metrics.classifier_accuracy(["Evidence"], ["Evidence"]) == 1.0
    assert metrics.classifier_accuracy(["Evidence", "Skill"], ["Evidence"]) == 0.5
    assert metrics.classifier_accuracy([], []) == 1.0
    assert metrics.classifier_accuracy(["Claim"], ["Evidence"]) == 0.0


def test_token_f1() -> None:
    assert metrics.token_f1("reduced latency 40%", ["reduced latency 40%"]) == 1.0
    assert metrics.token_f1("", ["gold"]) == 0.0
    assert 0.0 < metrics.token_f1("reduced latency 40% at scale", ["reduced latency"]) < 1.0


def test_a3_has_entity_free_queries() -> None:
    """A3 must be able to isolate role co-location from the categorical axis.

    Every original A3 query names a technology, so the role boost and the entity
    preference always fire together and their contributions cannot be separated. These
    entity-free queries name no vocabulary surface form at all, so the only available
    signal is rhetorical.

    If this fails, a vocabulary term was added that now appears in one of them - reword
    the query rather than deleting the test, or A3 goes back to being confounded.
    """
    from semrag.domains.vocab import load_vocab
    from semrag.query.constraints import extract_constraints

    vocab = load_vocab("recruiting")
    a3 = [q for q in load_golden("recruiting") if q.bucket == "A3"]
    entity_free = [q for q in a3 if not extract_constraints(q.query, vocab)]
    assert len(entity_free) >= 10, (
        f"only {len(entity_free)} of {len(a3)} A3 queries are entity-free; "
        "A3 cannot separate the role axis from the categorical axis"
    )
    # And they must still be role-targeted, or they test nothing.
    for q in entity_free:
        assert q.gold_roles, f"entity-free A3 query has no gold_roles: {q.query!r}"
        assert q.relevant_texts, f"entity-free A3 query has no gold spans: {q.query!r}"


def test_a1_queries_all_carry_gold_spans() -> None:
    """A1 is the single-role bucket - the cleanest place the role hypothesis can show.

    Five of its seven queries carried no `relevant_texts` until 2026-08-02, so A1's
    chunk metrics were computed from two queries and reported 0.000 for every rung. A
    bucket cannot be a guardrail or a result while it is invisible to the metric its
    hypothesis is stated in.
    """
    a1 = [q for q in load_golden("recruiting") if q.bucket == "A1"]
    assert a1
    missing = [q.query for q in a1 if not q.relevant_texts]
    assert not missing, f"A1 queries with no chunk-level ground truth: {missing}"
