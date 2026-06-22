from __future__ import annotations

from semrag.stages.parser_markdown import MarkdownParser

DOC = """# Resume

## Experience

- led migration reducing latency
- built ledger in python

Some closing paragraph.
"""


def test_offsets_round_trip() -> None:
    doc = MarkdownParser().parse("d", DOC, doc_type="recruiting")
    assert doc.structural_skeleton
    for el in doc.structural_skeleton:
        # Every element's offsets must slice back to real source text.
        assert doc.source_text[el.text_ref.start : el.text_ref.end]


def test_detects_kinds() -> None:
    doc = MarkdownParser().parse("d", DOC, doc_type="recruiting")
    kinds = {el.kind for el in doc.structural_skeleton}
    assert "Title" in kinds
    assert "Section" in kinds
    assert "ListItem" in kinds
    assert "Paragraph" in kinds


def test_list_items_text() -> None:
    doc = MarkdownParser().parse("d", DOC, doc_type="recruiting")
    items = [doc.text_of(el.text_ref) for el in doc.structural_skeleton if el.kind == "ListItem"]
    assert any("python" in t for t in items)
