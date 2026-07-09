"""In-process numpy vector store (the simplest local backend).

Implements the VectorStore interface. Embeddings are assumed L2-normalized, so cosine
similarity is a dot product. Persists to an .npz + .json pair for `semrag ingest`.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from semrag.model import SearchHit, Vector


class LocalVectorStore:
    def __init__(self) -> None:
        self._matrix: np.ndarray | None = None
        self._chunk_ids: list[str] = []
        self._doc_ids: list[str] = []
        self._roles: list[str] = []
        self._prefixes: list[str] = []

    def add(self, vectors: list[Vector]) -> None:
        if not vectors:
            return
        rows = [np.asarray(v.embedding, dtype=np.float32) for v in vectors]
        block = np.vstack(rows)
        self._matrix = block if self._matrix is None else np.vstack([self._matrix, block])
        for v in vectors:
            self._chunk_ids.append(v.chunk_id)
            self._doc_ids.append(v.doc_id)
            self._roles.append(v.role)
            self._prefixes.append(v.context_prefix)

    def search(
        self,
        query_embedding: np.ndarray,
        k: int,
        role_filter: tuple[str, ...] | None = None,
    ) -> list[SearchHit]:
        if self._matrix is None or self._matrix.shape[0] == 0:
            return []
        q = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        scores = self._matrix @ q

        idx = np.arange(self._matrix.shape[0])
        if role_filter is not None:
            allowed = set(role_filter)
            mask = np.array([r in allowed for r in self._roles], dtype=bool)
            idx = idx[mask]
            if idx.size == 0:
                return []

        order = idx[np.argsort(-scores[idx])][: max(k, 0)]
        return [
            SearchHit(
                chunk_id=self._chunk_ids[i],
                doc_id=self._doc_ids[i],
                role=self._roles[i],
                score=float(scores[i]),
                context_prefix=self._prefixes[i],
            )
            for i in order
        ]

    def embedding_of(self, chunk_id: str) -> np.ndarray | None:
        """First stored embedding for a chunk (edge building / expansion scoring)."""
        if self._matrix is None:
            return None
        try:
            row: np.ndarray = self._matrix[self._chunk_ids.index(chunk_id)]
        except ValueError:
            return None
        return row

    def reset(self) -> None:
        self._matrix = None
        self._chunk_ids = []
        self._doc_ids = []
        self._roles = []
        self._prefixes = []

    def __len__(self) -> int:
        return 0 if self._matrix is None else self._matrix.shape[0]

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        matrix = self._matrix if self._matrix is not None else np.zeros((0, 0))
        np.savez(d / "vectors.npz", matrix=matrix)
        (d / "meta.json").write_text(
            json.dumps(
                {
                    "chunk_ids": self._chunk_ids,
                    "doc_ids": self._doc_ids,
                    "roles": self._roles,
                    "prefixes": self._prefixes,
                }
            )
        )

    @classmethod
    def load(cls, directory: str | Path) -> LocalVectorStore:
        d = Path(directory)
        store = cls()
        npz = np.load(d / "vectors.npz")
        matrix = npz["matrix"]
        store._matrix = matrix if matrix.size else None
        meta = json.loads((d / "meta.json").read_text())
        store._chunk_ids = meta["chunk_ids"]
        store._doc_ids = meta["doc_ids"]
        store._roles = meta["roles"]
        store._prefixes = meta["prefixes"]
        return store
