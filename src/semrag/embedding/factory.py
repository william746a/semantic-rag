"""Select an embedding backend from settings, with a safe offline fallback."""

from __future__ import annotations

import structlog

from semrag.embedding.hashing import HashingEmbeddingModel
from semrag.interfaces import EmbeddingModel
from semrag.settings import Settings, load_settings

log = structlog.get_logger(__name__)


def build_embedding_model(settings: Settings | None = None) -> EmbeddingModel:
    settings = settings or load_settings()
    backend = settings.embedding_backend.lower()

    if backend in {"hashing", "hash"}:
        log.info("embedding_backend", backend="hashing", dim=settings.hashing_dim)
        return HashingEmbeddingModel(dim=settings.hashing_dim)

    if backend in {"sentence-transformers", "st", "sbert"}:
        try:
            from semrag.embedding.sentence_transformer import SentenceTransformerEmbeddingModel

            model = SentenceTransformerEmbeddingModel(settings.embedding_model)
            log.info("embedding_backend", backend="sentence-transformers", model=model.name)
            return model
        except ImportError:
            log.warning(
                "sentence_transformers_unavailable_falling_back_to_hashing",
                hint="install with `make install-st` for real embeddings",
            )
            return HashingEmbeddingModel(dim=settings.hashing_dim)

    raise ValueError(f"Unknown embedding backend: {settings.embedding_backend!r}")
