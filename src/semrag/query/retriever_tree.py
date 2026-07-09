"""B2 retriever: single-tree dual selection (DISRetrieval-style).

Scores the query against leaf AND internal-node vectors. Leaf hits are kept
directly; a relevant internal node is expanded into its child leaves (subtree
expansion) at a small discount, letting the tree pick retrieval granularity.
This is the real prior-art baseline the full design must beat (eval-design
section 3); it never filters BY role - structure only picks granularity.
"""

from __future__ import annotations

from semrag.interfaces import EmbeddingModel, VectorStore
from semrag.model import IngestArtifacts, SearchHit
from semrag.model.core import PLAIN_ROLE
from semrag.query.retriever import RetrievalResult
from semrag.stages.embedder_tree import NODE_ROLE


class TreeRetriever:
    def __init__(
        self,
        model: EmbeddingModel,
        store: VectorStore,
        artifacts: IngestArtifacts,
        *,
        expansion_discount: float = 0.98,
        pool_multiplier: int = 5,
    ) -> None:
        self._model = model
        self._store = store
        self._artifacts = artifacts
        self._discount = expansion_discount
        self._pool_multiplier = pool_multiplier

    def retrieve(self, query: str, k: int) -> RetrievalResult:
        q = self._model.encode([query])[0]
        pool = self._store.search(q, k * self._pool_multiplier, role_filter=None)

        best: dict[str, SearchHit] = {}
        audit: list[dict[str, object]] = []

        def offer(hit: SearchHit) -> None:
            current = best.get(hit.chunk_id)
            if current is None or hit.score > current.score:
                best[hit.chunk_id] = hit

        for hit in pool:
            if hit.role == NODE_ROLE:
                # Subtree expansion: a relevant internal node vouches for its leaves.
                for child in self._artifacts.children_of(hit.chunk_id):
                    offer(
                        SearchHit(
                            chunk_id=child.chunk_id,
                            doc_id=child.doc_id,
                            role=PLAIN_ROLE,
                            score=hit.score * self._discount,
                        )
                    )
                audit.append({"node": hit.chunk_id, "expanded": True})
            else:
                offer(hit)

        ranked = sorted(best.values(), key=lambda h: -h.score)[:k]
        return RetrievalResult(hits=ranked, audit=audit)
