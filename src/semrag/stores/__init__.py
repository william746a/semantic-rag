"""Swappable vector stores. Local numpy first; Qdrant/Neo4j as deferred placeholders."""

from semrag.stores.local import LocalVectorStore

__all__ = ["LocalVectorStore"]
