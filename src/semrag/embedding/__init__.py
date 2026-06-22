"""Embedding models behind the EmbeddingModel interface."""

from semrag.embedding.factory import build_embedding_model
from semrag.embedding.hashing import HashingEmbeddingModel

__all__ = ["HashingEmbeddingModel", "build_embedding_model"]
