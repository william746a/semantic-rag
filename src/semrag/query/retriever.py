"""Retrievers: turn a query into a ranked, chunk-deduped hit list.

PlainRetriever is the baseline (searches the single _plain vector per chunk).
RoleAwareRetriever exploits query-side roles: it searches the multi-vector-per-role
index and boosts hits whose role matches the classified query intent, then dedups by
chunk_id. Soft-over-hard: roles boost rather than hard-filter (DECISIONS 0008).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from semrag.interfaces import EmbeddingModel, QueryClassifier, QueryJoin, VectorStore
from semrag.model import SearchHit
from semrag.model.core import PLAIN_ROLE
from semrag.query.join import PassThroughJoin


@dataclass
class RetrievalResult:
    hits: list[SearchHit]
    roles: tuple[str, ...] = ()
    audit: list[dict[str, object]] = field(default_factory=list)


class PlainRetriever:
    def __init__(self, model: EmbeddingModel, store: VectorStore) -> None:
        self._model = model
        self._store = store

    def retrieve(self, query: str, k: int) -> RetrievalResult:
        q = self._model.encode([query])[0]
        hits = self._store.search(q, k, role_filter=(PLAIN_ROLE,))
        return RetrievalResult(hits=hits)


class RoleAwareRetriever:
    def __init__(
        self,
        model: EmbeddingModel,
        store: VectorStore,
        classifier: QueryClassifier,
        *,
        role_boost: float = 0.15,
        pool_multiplier: int = 5,
        join: QueryJoin | None = None,
    ) -> None:
        self._model = model
        self._store = store
        self._classifier = classifier
        self._role_boost = role_boost
        self._pool_multiplier = pool_multiplier
        self._join = join or PassThroughJoin()

    def retrieve(self, query: str, k: int) -> RetrievalResult:
        intent = self._classifier.classify(query)
        q = self._model.encode([intent.free_text or query])[0]
        pool = self._store.search(q, k * self._pool_multiplier, role_filter=None)

        boosted: dict[str, SearchHit] = {}
        audit: list[dict[str, object]] = []
        wanted = set(intent.roles)
        for hit in pool:
            matched = hit.role in wanted
            score = hit.score + (self._role_boost if matched else 0.0)
            current = boosted.get(hit.chunk_id)
            if current is None or score > current.score:
                boosted[hit.chunk_id] = hit.model_copy(update={"score": score})
            if matched:
                audit.append({"chunk_id": hit.chunk_id, "role": hit.role, "boosted": True})

        # The join sees the full role-boosted pool (not a pre-cut top-k) so gates and
        # preferences can rescue lower-ranked hits; it owns the final cut to k.
        ranked = sorted(boosted.values(), key=lambda h: -h.score)
        joined = self._join.join(intent, ranked, k)
        audit.extend(joined.audit)
        return RetrievalResult(hits=joined.hits, roles=intent.roles, audit=audit)
