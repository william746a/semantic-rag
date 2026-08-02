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

With a `locate` callback the bundle store also becomes a **candidate source**: a document
the arithmetic qualifies but similarity never surfaced is recalled into the pool rather
than lost. Without one the join is a pure re-ranker, which is what it was until
2026-08-02 and what `facet_join_no_recall` still is.
"""

from __future__ import annotations

from collections.abc import Callable

from semrag.interfaces import JoinResult, QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.stores.sqlite_graph import SQLiteGraphStore

# Locate the chunk covering a (doc_id, start, end) span; None when nothing covers it.
ChunkLocator = Callable[[str, int, int], str | None]


class CompositionJoin:
    def __init__(
        self,
        graph: SQLiteGraphStore,
        inner: object | None = None,
        *,
        locate: ChunkLocator | None = None,
        max_recalled: int = 3,
    ) -> None:
        self._graph = graph
        self._inner = inner
        self._locate = locate
        self._max_recalled = max_recalled

    def join(self, intent: QueryIntent, hits: list[SearchHit], k: int) -> JoinResult:
        ops = [c for c in intent.constraints if c.op != "match"]
        if self._inner is not None:
            # Give the inner join the full pool so its own top-k cut does not pre-empt
            # composition; composition owns the cut.
            inner_result = self._inner.join(intent, hits, len(hits) or k)  # type: ignore[attr-defined]
            hits, audit = inner_result.hits, list(inner_result.audit)
        else:
            audit = []
        if not ops:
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

        recalled = self._recall(ops, qualifying, hits, audit)
        hits = hits + recalled
        if not hits:
            return JoinResult(hits=[], audit=audit)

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

    def _recall(
        self,
        ops: list[QueryConstraint],
        qualifying: set[str],
        hits: list[SearchHit],
        audit: list[dict[str, object]],
    ) -> list[SearchHit]:
        """Pull in qualifying documents similarity never returned.

        FINDINGS §0.4: on *"5+ years of python"* `resume_alice` qualifies arithmetically
        and scores 0.832 instead of 1.000 purely because her chunks were not in the pool.
        Stratifying cannot fix that — there was nothing to promote.

        Recalled hits enter at the BOTTOM of the qualifying stratum (score below every
        genuinely retrieved qualifier), and the count is capped, because a document the
        arithmetic likes is not evidence that the asker wanted it. Recall only adds; it
        never reorders what similarity returned.
        """
        if self._locate is None or not qualifying:
            return []
        missing = qualifying - {h.doc_id for h in hits}
        if not missing:
            return []
        floor = min((h.score for h in hits if h.doc_id in qualifying), default=0.0)

        spans: dict[str, tuple[int, int]] = {}
        for op in ops:
            for doc_id, span in self._graph.bundle_spans(
                op.dimension, op.value, bound_with=op.bound_with, docs=missing
            ).items():
                spans.setdefault(doc_id, span)

        out: list[SearchHit] = []
        for doc_id in sorted(missing):
            found = spans.get(doc_id)
            if found is None:
                continue
            span = found
            chunk_id = self._locate(doc_id, span[0], span[1])
            if chunk_id is None:
                audit.append({"recall_failed": doc_id, "reason": "no chunk covers the bundle"})
                continue
            # Strictly below the floor, and ordered among themselves, so a recalled hit
            # can never outrank a document similarity actually found.
            out.append(
                SearchHit(
                    chunk_id=chunk_id,
                    doc_id=doc_id,
                    role="_plain",
                    score=floor - 1e-6 * (len(out) + 1),
                )
            )
            audit.append(
                {
                    "recalled": doc_id,
                    "chunk_id": chunk_id,
                    "cause": "composition",
                    "reason": "satisfies the aggregate but was not in the similarity pool",
                }
            )
            if len(out) >= self._max_recalled:
                break
        return out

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
