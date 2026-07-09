"""A3 rung B0: flat fixed-size chunker (plain RAG floor, eval-design section 3).

Ignores structure and spans entirely: sliding word windows with overlap over the raw
source text. Exists only as the bottom rung of the baseline ladder; every other rung
must beat it. Chunk text still stays offset-addressed (DECISIONS 0003).
"""

from __future__ import annotations

import re

from semrag.model import Chunk, Document, Span, TextRef, new_id

_WORD = re.compile(r"\S+")


class FlatChunker:
    def __init__(self, *, window_words: int = 100, overlap_words: int = 20) -> None:
        if overlap_words >= window_words:
            raise ValueError("overlap_words must be < window_words")
        self._window = window_words
        self._overlap = overlap_words

    def chunk(self, doc: Document, spans: list[Span]) -> list[Chunk]:
        words = list(_WORD.finditer(doc.source_text))
        if not words:
            return []
        chunks: list[Chunk] = []
        step = self._window - self._overlap
        i = 0
        while i < len(words):
            window = words[i : i + self._window]
            chunks.append(
                Chunk(
                    chunk_id=new_id("chunk"),
                    doc_id=doc.doc_id,
                    text_ref=TextRef(start=window[0].start(), end=window[-1].end()),
                    structural_path=(),
                    rhetorical_roles=(),
                )
            )
            if i + self._window >= len(words):
                break
            i += step
        return chunks
