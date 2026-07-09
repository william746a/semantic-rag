"""Layer 2 of the temporal design: the temporal index.

A sorted structure keyed by each chunk's anchor time (first event timestamp, else
doc timestamp) supporting time-range queries with an optional entity topic filter
(temporal design stage 2). Chunks without any timestamp are simply not indexed -
they remain reachable through vector search (graceful degradation, section 10).
"""

from __future__ import annotations

import bisect
from datetime import datetime

from semrag.model import Chunk


class TemporalIndex:
    def __init__(self) -> None:
        self._times: list[datetime] = []
        self._chunk_ids: list[str] = []
        self._doc_ids: list[str] = []
        self._topics: list[frozenset[str]] = []  # lowercased entity names per chunk
        self._topic_by_chunk: dict[str, frozenset[str]] = {}

    def add(self, chunks: list[Chunk], topics: dict[str, set[str]] | None = None) -> None:
        entries: list[tuple[datetime, str, str, frozenset[str]]] = []
        for c in chunks:
            anchor = c.temporal.anchor_time() if c.temporal else None
            if anchor is None:
                continue
            topic = frozenset(t.lower() for t in (topics or {}).get(c.chunk_id, set()))
            entries.append((anchor, c.chunk_id, c.doc_id, topic))
        merged = sorted(
            zip(self._times, self._chunk_ids, self._doc_ids, self._topics, strict=True)
        ) + sorted(entries)
        merged.sort(key=lambda e: e[0])
        self._times = [e[0] for e in merged]
        self._chunk_ids = [e[1] for e in merged]
        self._doc_ids = [e[2] for e in merged]
        self._topics = [e[3] for e in merged]
        self._topic_by_chunk = dict(zip(self._chunk_ids, self._topics, strict=True))

    def range_query(
        self,
        start: datetime,
        end: datetime,
        topic_filter: set[str] | None = None,
    ) -> list[str]:
        """chunk_ids anchored in [start, end], time-ordered; optionally topic-gated."""
        lo = bisect.bisect_left(self._times, start)
        hi = bisect.bisect_right(self._times, end)
        wanted = {t.lower() for t in topic_filter} if topic_filter else None
        out: list[str] = []
        for i in range(lo, hi):
            if wanted is not None and not (wanted & self._topics[i]):
                continue
            out.append(self._chunk_ids[i])
        return out

    def topics_of(self, chunk_id: str) -> set[str]:
        return set(self._topic_by_chunk.get(chunk_id, frozenset()))

    def __len__(self) -> int:
        return len(self._times)
