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
