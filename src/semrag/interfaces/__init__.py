"""Swappable stage and store interfaces (Protocols).

Every pipeline stage is a Protocol so concrete implementations can be swapped per
experiment without touching callers. Deferred Pipeline B / query-join interfaces are
declared here too, to reserve the seams (see DECISIONS.md 0005, 0006, 0008).
"""

from semrag.interfaces.stages import (
    Annotator,
    Chunker,
    EmbeddingModel,
    EntityExtractor,
    GraphStore,
    JoinResult,
    QueryClassifier,
    QueryConstraint,
    QueryIntent,
    QueryJoin,
    RoleEmbedder,
    SourceParser,
    VectorStore,
)

__all__ = [
    "Annotator",
    "Chunker",
    "EmbeddingModel",
    "EntityExtractor",
    "GraphStore",
    "JoinResult",
    "QueryClassifier",
    "QueryConstraint",
    "QueryIntent",
    "QueryJoin",
    "RoleEmbedder",
    "SourceParser",
    "VectorStore",
]
