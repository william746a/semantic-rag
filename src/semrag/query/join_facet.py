"""Q4 (composition): resolve aggregation operators against the bundle store.

Wraps an inner join (normally `GatePreferenceJoin`) rather than replacing it: the inner
join runs over the whole pool, then compositional constraints stratify what it produced
and own the final cut to k. Composition is the outermost step because it answers a
different kind of question — not "is this document about python" but "does this
document's python add up to five years at one employer".

Soft over hard, per DECISIONS 0008: a document that fails the aggregate is *outranked*,
never dropped on absence, and every demotion carries an audit reason. A document with no
bundles at all is unknown, not disqualified — an extractor that missed a date must not
silently delete a candidate.
"""

from __future__ import annotations

from semrag.interfaces import JoinResult, QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.stores.sqlite_graph import SQLiteGraphStore


class CompositionJoin:
    def __init__(self, graph: SQLiteGraphStore, inner: object | None = None) -> None:
        self._graph = graph
        self._inner = inner

    def join(self, intent: QueryIntent, hits: list[SearchHit], k: int) -> JoinResult:
        ops = [c for c in intent.constraints if c.op != "match"]
        if self._inner is not None:
            # Give the inner join the full pool so its own top-k cut does not pre-empt
            # composition; composition owns the cut.
            inner_result = self._inner.join(intent, hits, len(hits) or k)  # type: ignore[attr-defined]
            hits, audit = inner_result.hits, list(inner_result.audit)
        else:
            audit = []
        if not ops or not hits:
            return JoinResult(hits=hits[:k], audit=audit)

        qualifying: set[str] | None = None
        for op in ops:
            docs = self._qualifying(op)
            qualifying = docs if qualifying is None else (qualifying & docs)
            audit.append(
                {
                    "composition": op.op,
                    "dimension": op.dimension,
                    "value": op.value,
                    "months": op.months,
                    "per_group": op.per_group,
                    "bound_with": list(op.bound_with),
                    "qualifying": sorted(docs),
                }
            )
        qualifying = qualifying or set()

        # Known-qualifying first, everything else after, score order within each stratum.
        ordered = sorted(hits, key=lambda h: (0 if h.doc_id in qualifying else 1, -h.score))
        kept = ordered[:k]
        for hit in ordered[k:]:
            if hit.doc_id not in qualifying:
                audit.append(
                    {
                        "dropped": hit.doc_id,
                        "chunk_id": hit.chunk_id,
                        "cause": "composition",
                        "reason": "outranked by documents satisfying the aggregate",
                    }
                )
        return JoinResult(hits=kept, audit=audit)

    def _qualifying(self, op: QueryConstraint) -> set[str]:
        if op.op == "before":
            earliest = self._graph.earliest_use(op.dimension, op.value, bound_with=op.bound_with)
            cutoff = op.before_month or "0000-00"
            return {doc for doc, month in earliest.items() if month < cutoff}

        totals = self._graph.months_per_doc(
            op.dimension, op.value, bound_with=op.bound_with, per_group=op.per_group
        )
        if not totals:
            return set()
        if op.op == "max":
            best = max(totals.values())
            return {doc for doc, months in totals.items() if months == best}
        threshold = op.months or 0
        return {doc for doc, months in totals.items() if months >= threshold}
