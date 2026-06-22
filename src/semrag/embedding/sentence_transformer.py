"""Local sentence-transformers embedding model (the default real backend)."""

from __future__ import annotations

import numpy as np


class SentenceTransformerEmbeddingModel:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - exercised only without the extra
            raise ImportError(
                "sentence-transformers is not installed. Run `make install-st` "
                "(or `pip install -e '.[st]'`), or set SEMRAG_EMBEDDING_BACKEND=hashing."
            ) from exc

        self._model = SentenceTransformer(model_name)
        self._name = model_name
        self._dim = int(self._model.get_sentence_embedding_dimension())

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def name(self) -> str:
        return self._name

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dim), dtype=np.float32)
        arr = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(arr, dtype=np.float32)
