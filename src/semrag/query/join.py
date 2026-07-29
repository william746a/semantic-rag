"""Q3/Q4: the query-time join of graph facts and vector hits (DECISIONS 0008).

Hybrid by constraint type (handoff section 5):

- Gates hard-prioritize on KNOWN-PRESENCE above the constraint's confidence
  threshold. Absence / low confidence = unknown, never excluded: an unknown doc can
  only be outranked by known-present docs, and any hit that falls out of the top-k
  that way carries an audit reason. Nothing is dropped on absence.
- Preferences add a soft scoring term (beta * weight per matched constraint).
- Both match through the controlled vocabulary's fuzzy expansion, so "fintech" hits
  payments/banking/trading and an unnormalized value degrades to a near-miss.
- Relaxation ladder: if known-present hits cannot fill k, gates relax to
  preferences (audited) rather than starving the result set.

The asymmetry behind all of it: a false negative (dropping a qualified candidate) is
costly and invisible; a false positive is cheap. Soft-over-hard, always auditable.
"""

from __future__ import annotations

from semrag.domains.vocab import Vocabulary
from semrag.interfaces import JoinResult, QueryConstraint, QueryIntent
from semrag.model import SearchHit
from semrag.stores.sqlite_graph import SQLiteGraphStore


class PassThroughJoin:
    """No-graph fallback: keeps the QueryJoin seam wired with zero behavior."""

    def join(self, intent: QueryIntent, hits: list[SearchHit], k: int) -> JoinResult:
        return JoinResult(hits=hits[:k])


class GatePreferenceJoin:
    def __init__(
        self,
        graph: SQLiteGraphStore,
        vocab: Vocabulary,
        *,
        beta: float = 0.1,
        mode: str = "hybrid",
    ) -> None:
        """mode is an ABLATION toggle (eval-design section 6.5), default 'hybrid':

        - 'hybrid': constraints keep their classified gate/preference kind (the
          shipped behavior, DECISIONS 0008).
        - 'hard': every constraint becomes a gate AND unknown docs are truly
          dropped (the rejected uniform-hard-filter design, kept only to measure
          its false-negative cost - expect rel_drops to rise).
        - 'soft': every constraint becomes a preference; no gating at all.
        """
        if mode not in ("hybrid", "hard", "soft"):
            raise ValueError(f"Unknown join mode {mode!r}")
        self._graph = graph
        self._vocab = vocab
        self._beta = beta
        self._mode = mode

    def join(self, intent: QueryIntent, hits: list[SearchHit], k: int) -> JoinResult:
        if not any(c.op == "match" for c in intent.constraints) or not hits:
            return JoinResult(hits=hits[:k])

        audit: list[dict[str, object]] = []
        # Compositional constraints (op != 'match') are resolved by CompositionJoin
        # against the bundle store; this join only understands categorical presence.
        constraints = [c for c in intent.constraints if c.op == "match"]
        if self._mode == "hard":
            constraints = [c.model_copy(update={"kind": "gate"}) for c in constraints]
        elif self._mode == "soft":
            constraints = [c.model_copy(update={"kind": "preference"}) for c in constraints]
        gates = [c for c in constraints if c.kind == "gate"]
        prefs = [c for c in constraints if c.kind == "preference"]

        if self._mode == "hard" and gates:
            # Ablation-only: uniform hard pre-filter (the rejected alternative).
            present_per_gate = [self._matched_docs(c, c.confidence_threshold) for c in gates]
            kept_hard: list[SearchHit] = []
            for hit in hits:
                if all(hit.doc_id in p for p in present_per_gate):
                    kept_hard.append(hit)
                else:
                    audit.append(
                        {
                            "dropped": hit.doc_id,
                            "chunk_id": hit.chunk_id,
                            "cause": "gate",
                            "reason": "hard mode: not known-present for all gates",
                        }
                    )
            return JoinResult(hits=kept_hard[:k], audit=audit)

        # --- Gates: known-presence sets per constraint (confidence-gated) --------
        gate_pass: dict[str, bool] = {}
        if gates:
            present_per_gate = [self._matched_docs(c, c.confidence_threshold) for c in gates]
            for hit in hits:
                gate_pass[hit.chunk_id] = all(hit.doc_id in p for p in present_per_gate)

            n_pass = sum(1 for h in hits if gate_pass[h.chunk_id])
            if n_pass < k:
                # Relaxation ladder: not enough known-present docs; gates soften to
                # preferences instead of starving the result set below k.
                audit.append(
                    {
                        "relaxed_gates": [c.value for c in gates],
                        "reason": f"known-present hits ({n_pass}) < k ({k})",
                    }
                )
                prefs = prefs + [c.model_copy(update={"kind": "preference"}) for c in gates]
                gates = []
                gate_pass = {}

        # --- Preferences: soft scoring term over matched docs --------------------
        scored: list[tuple[float, SearchHit]] = []
        pref_matches = [(c, self._matched_docs(c, 0.0)) for c in prefs]
        for hit in hits:
            bonus = 0.0
            for c, matched in pref_matches:
                if hit.doc_id in matched:
                    bonus += self._beta * c.weight
                    audit.append({"chunk_id": hit.chunk_id, "preference": c.value, "boosted": True})
            scored.append((hit.score + bonus, hit))

        # --- Fuse: known-present stratum first, then unknowns; score within -------
        def sort_key(item: tuple[float, SearchHit]) -> tuple[int, float]:
            score, hit = item
            stratum = 0 if (not gates or gate_pass.get(hit.chunk_id)) else 1
            return (stratum, -score)

        ordered = sorted(scored, key=sort_key)
        kept = [hit.model_copy(update={"score": score}) for score, hit in ordered[:k]]
        for _score, hit in ordered[k:]:
            # Auditable outranking - never a filter on absence (DECISIONS 0008).
            # cause="gate" marks join-caused exclusions (the false-negative metric);
            # cause="rank" is an ordinary top-k cutoff any retriever would apply.
            if gates and not gate_pass.get(hit.chunk_id):
                cause = "gate"
                reason = "outranked by known-present hits for gate(s) " + ", ".join(
                    c.value for c in gates
                )
            else:
                cause = "rank"
                reason = "below top-k after preference scoring"
            audit.append(
                {"dropped": hit.doc_id, "chunk_id": hit.chunk_id, "cause": cause, "reason": reason}
            )
        return JoinResult(hits=kept, audit=audit)

    def _matched_docs(self, c: QueryConstraint, min_confidence: float) -> dict[str, float]:
        expanded = self._vocab.expand(c.value, c.dimension or None)
        return self._graph.docs_with(c.dimension, expanded, min_confidence)
