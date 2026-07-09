"""Layer 3 of the temporal design: the relationship graph.

Builds chunk-to-chunk edges into the shared SQLite graph after ingest:

- sequential (intra-doc, always `extends`, weight 1.0) from the temporalizer's
  predecessor/successor links;
- topical (cross-doc) via the design's section 5.1 heuristic (1): candidate pairs
  are similarity-gated (open question 5 - only pairs that already cluster), then
  cosine > reinforce_cosine AND entity overlap > entity_overlap => `reinforces`
  (restates the same content), otherwise `extends` (adds new information).
  Pass an LLM client to judge candidate pairs instead (the design's opt-in
  option 3, for paraphrase duplicates the cosine heuristic misses); judgments are
  disk-cached like every completion (DECISIONS T004).

Cross-doc `precedes` edges are not materialized: the temporal index already serves
stage-2 range expansion, so they would be dead bookkeeping at this scale.

Also derives each chunk's entity topic set (mention offsets intersected with the
chunk's text_ref) for the temporal index's topic filter.
"""

from __future__ import annotations

import numpy as np
import structlog

from semrag.interfaces import VectorStore
from semrag.llm import LLMClient
from semrag.model import Chunk, IngestArtifacts
from semrag.stores.sqlite_graph import SQLiteGraphStore

log = structlog.get_logger(__name__)

_JUDGE_SYSTEM = (
    "You compare two passages from different documents for a retrieval system. "
    'Reply with ONLY JSON: {"relation": "reinforces"} if passage B restates the '
    "same facts as passage A with no new information (a duplicate/paraphrase), or "
    '{"relation": "extends"} if B adds new information beyond A.'
)


class EdgeBuilder:
    def __init__(
        self,
        *,
        candidate_cosine: float = 0.80,
        reinforce_cosine: float = 0.92,
        entity_overlap: float = 0.8,
        llm: LLMClient | None = None,
    ) -> None:
        self._candidate = candidate_cosine
        self._reinforce = reinforce_cosine
        self._overlap = entity_overlap
        self._llm = llm

    def build(
        self,
        artifacts: IngestArtifacts,
        store: VectorStore,
        graph: SQLiteGraphStore,
    ) -> dict[str, set[str]]:
        """Write edges into the graph; return chunk_id -> entity topic set."""
        chunks = [c for c in artifacts.chunks.values() if c.granularity == "leaf"]
        topics = {c.chunk_id: self._topics_of(c, graph) for c in chunks}

        edges: list[tuple[str, str, str, str, float, str | None]] = []
        for c in chunks:
            if c.temporal and c.temporal.successor_id:
                edges.append(
                    (c.chunk_id, c.temporal.successor_id, "sequential", "extends", 1.0, None)
                )

        # Topical edges, similarity-gated to already-clustering cross-doc pairs.
        ids = [c.chunk_id for c in chunks]
        vecs = [store.embedding_of(cid) for cid in ids]
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = chunks[i], chunks[j]
                if a.doc_id == b.doc_id:
                    continue
                va, vb = vecs[i], vecs[j]
                if va is None or vb is None:
                    continue
                cos = float(np.dot(va, vb))
                if cos < self._candidate:
                    continue
                if self._llm is not None:
                    edge_type = self._judge(artifacts, a, b)
                    rationale = f"llm cos={cos:.3f}"
                else:
                    overlap = _entity_overlap(topics[a.chunk_id], topics[b.chunk_id])
                    if cos >= self._reinforce and overlap >= self._overlap:
                        edge_type, rationale = "reinforces", f"cos={cos:.3f} overlap={overlap:.2f}"
                    else:
                        edge_type, rationale = "extends", f"cos={cos:.3f} overlap={overlap:.2f}"
                # Reinforces is symmetric; store both directions for cheap lookups.
                edges.append((a.chunk_id, b.chunk_id, "topical", edge_type, cos, rationale))
                edges.append((b.chunk_id, a.chunk_id, "topical", edge_type, cos, rationale))

        if edges:
            graph.add_chunk_edges(edges)
        return topics

    def _judge(self, artifacts: IngestArtifacts, a: Chunk, b: Chunk) -> str:
        """LLM pairwise reinforces/extends judgment (design 5.1 option 3)."""
        assert self._llm is not None
        prompt = (
            f"Passage A ({a.doc_id}):\n{artifacts.text_of_chunk(a.chunk_id)}\n\n"
            f"Passage B ({b.doc_id}):\n{artifacts.text_of_chunk(b.chunk_id)}"
        )
        raw = self._llm.complete_json(prompt, system=_JUDGE_SYSTEM)
        relation = raw.get("relation") if isinstance(raw, dict) else None
        if relation not in ("reinforces", "extends"):
            log.warning("edge_judge_bad_reply", got=relation)
            return "extends"  # soft default: never collapse on a bad judgment
        return str(relation)

    def _topics_of(self, chunk: Chunk, graph: SQLiteGraphStore) -> set[str]:
        out: set[str] = set()
        for name, _type, start, end, _conf in graph.mentions_for_doc(chunk.doc_id):
            if start < chunk.text_ref.end and end > chunk.text_ref.start:
                out.add(name.lower())
        return out


def _entity_overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))
