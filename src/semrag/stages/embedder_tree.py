"""A4 rung B2: tree embedder. One plain vector per chunk; node chunks get the
NODE_ROLE key so they are only reachable through the tree retriever's dual
selection, never through a plain _plain-filtered search."""

from __future__ import annotations

from semrag.interfaces import EmbeddingModel
from semrag.model import Chunk, Document, Vector
from semrag.model.core import PLAIN_ROLE

NODE_ROLE = "_node"


class TreeEmbedder:
    def embed(self, doc: Document, chunks: list[Chunk], model: EmbeddingModel) -> list[Vector]:
        texts = [doc.text_of(c.text_ref) for c in chunks]
        embeddings = model.encode(texts)
        vectors: list[Vector] = []
        for c, emb in zip(chunks, embeddings, strict=True):
            vectors.append(
                Vector(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    role=NODE_ROLE if c.granularity == "node" else PLAIN_ROLE,
                    context_prefix="",
                    embedding=emb,
                    metadata={"structural_path": list(c.structural_path)},
                )
            )
        return vectors
