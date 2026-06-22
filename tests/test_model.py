from __future__ import annotations

import pytest
from pydantic import ValidationError

from semrag.model import Document, TextRef


def test_textref_rejects_reversed_interval() -> None:
    with pytest.raises(ValidationError):
        TextRef(start=10, end=5)


def test_document_text_of_returns_slice() -> None:
    text = "hello world"
    doc = Document(doc_id="d", source_text=text, doc_type="general")
    assert doc.text_of(TextRef(start=0, end=5)) == "hello"
    assert doc.text_of(TextRef(start=6, end=11)) == "world"
