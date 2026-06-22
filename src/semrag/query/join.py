"""Q3/Q4 (deferred): gate/preference join + fusion. Reserved seam (DECISIONS 0008).

The first slice has no Pipeline B graph, so there are no gates yet. This pass-through
keeps the QueryJoin seam wired so the gate/preference logic can drop in later without
changing the retriever's callers. Every future drop must carry an audit reason.
"""

from __future__ import annotations

from semrag.interfaces import QueryIntent
from semrag.model import SearchHit


class PassThroughJoin:
    def join(self, intent: QueryIntent, hits: list[SearchHit]) -> list[SearchHit]:
        return hits
