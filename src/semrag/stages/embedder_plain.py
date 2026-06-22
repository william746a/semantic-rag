"""A4 baseline: plain embedder. One vector per chunk, no path prefix, no roles."""

from __future__ import annotations

from semrag.interfaces import EmbeddingModel
from semrag.model import Chunk, Document, Vector
from semrag.model.core import PLAIN_ROLE


class PlainEmbedder:
    def embed(self, doc: Document, chunks: list[Chunk], model: EmbeddingModel) -> list[Vector]:
        texts = [doc.text_of(c.text_ref) for c in chunks]
        embeddings = model.encode(texts)
        vectors: list[Vector] = []
        for c, emb in zip(chunks, embeddings, strict=True):
            vectors.append(
                Vector(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    role=PLAIN_ROLE,
                    context_prefix="",
                    embedding=emb,
                    metadata={"structural_path": list(c.structural_path)},
                )
            )
        return vectors
