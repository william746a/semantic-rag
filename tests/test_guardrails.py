"""Contract tests enforcing the load-bearing decisions in DECISIONS.md."""

from __future__ import annotations

import pytest

from semrag.domains import get_domain
from semrag.model import Chunk, Document, Span
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.parser_markdown import MarkdownParser

SAMPLE = "# Title\n\nNote: do not block the loop.\n\n- proficient in python\n"


def _doc() -> Document:
    return MarkdownParser().parse("d1", SAMPLE, doc_type="general")


def test_source_text_immutable() -> None:
    """DECISIONS 0002: Document.source_text cannot be rewritten."""
    doc = _doc()
    with pytest.raises(Exception):  # noqa: B017 - pydantic frozen raises ValidationError
        doc.source_text = "mutated"  # type: ignore[misc]


def test_annotation_is_standoff() -> None:
    """DECISIONS 0001: annotations are offset spans, not inline markup; source unchanged."""
    assert "text" not in Span.model_fields
    doc = _doc()
    before = doc.source_text
    spans = HeuristicAnnotator(get_domain("general")).annotate(doc)
    assert spans, "expected at least one span"
    for s in spans:
        # The span maps to a real slice of the untouched source text.
        assert doc.source_text[s.start : s.end] == before[s.start : s.end]
    assert doc.source_text == before


def test_chunk_stores_no_text() -> None:
    """DECISIONS 0003: chunk text stored once via text_ref; no text copy on Chunk."""
    assert "text" not in Chunk.model_fields
    assert "text_ref" in Chunk.model_fields


def test_rhetorical_tagset_is_closed() -> None:
    """Rejected alternative: open-ended taxonomy. Annotator only emits closed tags."""
    domain = get_domain("general")
    doc = _doc()
    spans = HeuristicAnnotator(domain).annotate(doc)
    allowed = set(domain.rhetorical_tags)
    assert all(s.tag in allowed for s in spans)


def test_annotator_is_multi_label() -> None:
    """DECISIONS 0009: a passage that plays two roles gets two spans, not an argmax.

    This is the guardrail for the defect that made the multi-role data model
    unexercised: one span per leaf meant no chunk ever carried more than one role,
    so A3 and the role_single ablation were testing nothing.
    """
    domain = get_domain("recruiting")
    doc = MarkdownParser().parse(
        "d", "# T\n\n- reduced latency 40% while proficient in python\n", "recruiting"
    )
    spans = HeuristicAnnotator(domain, multi_label=True).annotate(doc)
    tags = {s.tag for s in spans}
    assert {"Evidence", "Skill"} <= tags, f"expected both roles, got {tags}"

    single = HeuristicAnnotator(domain, multi_label=False).annotate(doc)
    assert len({s.tag for s in single}) == 1, "multi_label=False must restore argmax"


def test_multi_label_annotation_yields_multi_role_chunks() -> None:
    """The point of DECISIONS 0009: overlapping spans must reach the chunk."""
    from semrag.stages.chunker_role_aware import RoleAwareChunker

    domain = get_domain("recruiting")
    doc = MarkdownParser().parse(
        "d", "# T\n\n- reduced latency 40% while proficient in python\n", "recruiting"
    )
    spans = HeuristicAnnotator(domain, multi_label=True).annotate(doc)
    chunks = RoleAwareChunker().chunk(doc, spans)
    assert any(len(c.rhetorical_roles) > 1 for c in chunks), (
        "multi-label spans must produce a multi-role chunk; if this fails the "
        "multi-vector-per-role design is not being exercised"
    )


def test_mention_role_marks_demonstrated_skill() -> None:
    """Demonstrated roles, not just declared ones (DECISIONS 0009).

    A bullet naming a known technology demonstrates Skill even though it uses no
    declarative 'proficient in' language. Without this the recruiting corpus never
    co-locates Skill with Evidence, which is exactly what A3 asks for.
    """
    from semrag.domains.vocab import load_vocab

    domain = get_domain("recruiting")
    doc = MarkdownParser().parse(
        "d", "# T\n\n- led the sharded postgres migration, cutting p99 by 42%\n", "recruiting"
    )
    without = {s.tag for s in HeuristicAnnotator(domain, vocab=None).annotate(doc)}
    with_vocab = {
        s.tag for s in HeuristicAnnotator(domain, vocab=load_vocab("recruiting")).annotate(doc)
    }
    assert "Skill" not in without
    assert "Skill" in with_vocab
    assert with_vocab <= set(domain.rhetorical_tags), "mentions must not widen the tagset"


def test_summary_tag_is_never_assigned_in_recruiting() -> None:
    """A0's must-not-help guardrail depends on this.

    "overview" / "who is" fire the Summary QUERY rule, so the A0 queries are role-targeted
    from the classifier's side. They remain a valid guardrail only because the Summary
    ANNOTATION rule keys on the literal word "summary", which appears solely in "## Summary"
    headings - and headings are Section elements, not the Paragraph/ListItem/CodeBlock
    leaves the annotator walks. So no chunk is ever tagged Summary and the role boost
    matches nothing.

    If this fails, someone made the Summary rule fire: the A0 queries have become
    role-aligned and must be relabelled (or reworded) before any A0 number is trusted.
    """
    import os

    os.environ["SEMRAG_EMBEDDING_BACKEND"] = "hashing"
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.settings import load_settings

    _store, artifacts = build_index(
        "role_aware", "recruiting", build_embedding_model(load_settings())
    )
    assigned = {s.tag for spans in artifacts.spans.values() for s in spans}
    assert "Summary" in get_domain("recruiting").rhetorical_tags, "tagset changed"
    assert "Summary" not in assigned, (
        "Summary is now assigned to recruiting chunks, so the A0 queries "
        "('overview', 'who is') are role-aligned and A0 is no longer a guardrail"
    )
