"""A4 role-aware: path-prefixed, multi-vector-per-role embedder (DECISIONS 0003/0004).

For each chunk, emit one vector per rhetorical role. Each vector embeds a rendered
context prefix ("Section: X > Role: Caveat") plus the chunk text, so a span is
embedded aware of its lineage. Chunks with no role fall back to a single
default-role vector so they remain retrievable.
"""

from __future__ import annotations

from semrag.interfaces import EmbeddingModel
from semrag.model import Chunk, Document, Vector
from semrag.model.core import PLAIN_ROLE


class PathPrefixedEmbedder:
    def __init__(self, *, use_prefix: bool = True) -> None:
        # Ablation toggle (eval-design section 6): multi-vector-per-role with the
        # rendered path prefix off isolates the contextual-retrieval contribution.
        self._use_prefix = use_prefix

    def embed(self, doc: Document, chunks: list[Chunk], model: EmbeddingModel) -> list[Vector]:
        plans: list[tuple[Chunk, str, str, str]] = []  # (chunk, role, prefix, text_to_embed)
        for c in chunks:
            chunk_text = doc.text_of(c.text_ref)
            roles = c.rhetorical_roles or (PLAIN_ROLE,)
            for role in roles:
                prefix = _render_prefix(c.structural_path, role) if self._use_prefix else ""
                plans.append((c, role, prefix, f"{prefix}\n{chunk_text}".strip()))

        embeddings = model.encode([p[3] for p in plans])
        vectors: list[Vector] = []
        for (c, role, prefix, _), emb in zip(plans, embeddings, strict=True):
            vectors.append(
                Vector(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    role=role,
                    context_prefix=prefix,
                    embedding=emb,
                    metadata={
                        "structural_path": list(c.structural_path),
                        "rhetorical_roles": list(c.rhetorical_roles),
                    },
                )
            )
        return vectors


def _render_prefix(structural_path: tuple[str, ...], role: str) -> str:
    parts = list(structural_path)
    if role != PLAIN_ROLE:
        parts.append(f"Role: {role}")
    return " > ".join(parts)
