"""The temporal design's four-stage retrieval pipeline (section 6).

Stage 1  semantic anchoring    - vector search picks anchors
Stage 2  temporal expansion    - intra-doc predecessor/successor + cross-doc
                                 time-window range query (topic-gated)
Stage 3  complementarity filter- skip chunks whose `reinforces` partner is already
                                 selected (MMR-style, edge-aware)
Stage 4  chronological reorder - the LLM receives time-ordered evidence, not
                                 similarity-ranked order

Composite scoring (section 6.1): alpha * semantic_sim + beta * temporal_proximity
to the anchor. temporal_min runs stages 1+4 only (design Phase 1); temporal_full
runs all four. Chunks without timestamps sort last, preserving score order -
graceful degradation (section 10).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from semrag.interfaces import EmbeddingModel, VectorStore
from semrag.model import IngestArtifacts, SearchHit
from semrag.model.core import PLAIN_ROLE
from semrag.query.retriever import RetrievalResult
from semrag.stores.sqlite_graph import SQLiteGraphStore
from semrag.stores.temporal import TemporalIndex


class TemporalRetriever:
    def __init__(
        self,
        model: EmbeddingModel,
        store: VectorStore,
        artifacts: IngestArtifacts,
        temporal_index: TemporalIndex,
        graph: SQLiteGraphStore | None = None,
        *,
        expand: bool = True,
        complementarity: bool = True,
        window_days: int = 270,
        alpha: float = 0.85,
        beta: float = 0.15,
    ) -> None:
        self._model = model
        self._store = store
        self._artifacts = artifacts
        self._index = temporal_index
        self._graph = graph
        self._expand = expand
        self._complementarity = complementarity
        self._window = timedelta(days=window_days)
        self._alpha = alpha
        self._beta = beta

    def retrieve(self, query: str, k: int) -> RetrievalResult:
        q = self._model.encode([query])[0]
        audit: list[dict[str, object]] = []

        # Stage 1: semantic anchoring.
        anchors = self._store.search(q, k * 2, role_filter=(PLAIN_ROLE,))
        scores: dict[str, float] = {}
        for a in anchors:
            scores[a.chunk_id] = self._alpha * a.score + self._beta

        # Stage 2: temporal expansion.
        if self._expand:
            for a in anchors:
                chunk = self._artifacts.chunks.get(a.chunk_id)
                meta = chunk.temporal if chunk else None
                if meta is None:
                    continue
                neighbors = [i for i in (meta.predecessor_id, meta.successor_id) if i]
                anchor_time = meta.anchor_time()
                if anchor_time is not None:
                    topics = self._index.topics_of(a.chunk_id)
                    neighbors.extend(
                        self._index.range_query(
                            anchor_time - self._window,
                            anchor_time + self._window,
                            topic_filter=topics or None,
                        )
                    )
                for cid in neighbors:
                    if cid in scores or cid not in self._artifacts.chunks:
                        continue
                    scores[cid] = self._score(q, cid, anchor_time)
                    audit.append({"chunk_id": cid, "expanded_from": a.chunk_id})

        # Stage 3: complementarity filter (collapse `reinforces` duplicates).
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        selected: list[tuple[str, float]] = []
        chosen: set[str] = set()
        for cid, score in ranked:
            if self._complementarity and self._graph is not None:
                partners = {
                    target
                    for target, _kind, edge_type, _w in self._graph.edges_from(cid)
                    if edge_type == "reinforces"
                }
                if partners & chosen:
                    audit.append({"chunk_id": cid, "skipped": "reinforces-duplicate"})
                    continue
            selected.append((cid, score))
            chosen.add(cid)
            if len(selected) >= k:
                break

        # Stage 4: chronological reordering (timestamped first, in time order).
        def time_key(item: tuple[str, float]) -> tuple[int, datetime | float]:
            cid, score = item
            chunk = self._artifacts.chunks[cid]
            anchor = chunk.temporal.anchor_time() if chunk.temporal else None
            return (0, anchor) if anchor is not None else (1, -score)

        selected.sort(key=time_key)
        hits = [
            SearchHit(
                chunk_id=cid,
                doc_id=self._artifacts.chunks[cid].doc_id,
                role=PLAIN_ROLE,
                score=score,
            )
            for cid, score in selected
        ]
        return RetrievalResult(hits=hits, audit=audit)

    def _score(self, q: np.ndarray, chunk_id: str, anchor_time: datetime | None) -> float:
        emb = self._store.embedding_of(chunk_id)
        sim = float(np.dot(q, emb)) if emb is not None else 0.0
        chunk = self._artifacts.chunks[chunk_id]
        t = chunk.temporal.anchor_time() if chunk.temporal else None
        proximity = 0.0
        if anchor_time is not None and t is not None:
            delta = abs((t - anchor_time).days)
            proximity = max(0.0, 1.0 - delta / max(self._window.days, 1))
        return self._alpha * sim + self._beta * proximity
