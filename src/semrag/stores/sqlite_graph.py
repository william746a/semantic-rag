"""SQLite property-graph store (B3 + the temporal design's relationship graph).

Entities are stored once, canonicalized; every relationship is an edge carrying the
provenance/quantitative payload (DECISIONS 0006). Two edge families share the table:

- mention edges: doc -> entity, with standoff offsets + confidence (Pipeline B)
- chunk edges:   chunk -> chunk, kind in {sequential, temporal, topical} with
                 edge_type in {extends, precedes, reinforces} (temporal design 4.2)

In-memory by default; pass a path to persist.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from semrag.model import Entity, EntityMention, FacetBundle

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    canonical_name TEXT NOT NULL,
    type           TEXT NOT NULL,
    aliases        TEXT NOT NULL DEFAULT '[]',
    confidence     REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (canonical_name, type)
);
CREATE TABLE IF NOT EXISTS mentions (
    doc_id         TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    type           TEXT NOT NULL,
    start          INTEGER NOT NULL,
    end            INTEGER NOT NULL,
    confidence     REAL NOT NULL DEFAULT 1.0
);
CREATE INDEX IF NOT EXISTS idx_mentions_lookup ON mentions (type, canonical_name);
CREATE INDEX IF NOT EXISTS idx_mentions_doc ON mentions (doc_id);
CREATE TABLE IF NOT EXISTS chunk_edges (
    source_chunk_id TEXT NOT NULL,
    target_chunk_id TEXT NOT NULL,
    edge_kind       TEXT NOT NULL,  -- sequential | temporal | topical
    edge_type       TEXT NOT NULL,  -- extends | precedes | reinforces
    weight          REAL NOT NULL DEFAULT 1.0,
    rationale       TEXT
);
CREATE INDEX IF NOT EXISTS idx_edges_source ON chunk_edges (source_chunk_id);
CREATE TABLE IF NOT EXISTS bundles (
    bundle_id   TEXT PRIMARY KEY,
    doc_id      TEXT NOT NULL,
    start       INTEGER NOT NULL,
    end         INTEGER NOT NULL,
    months      INTEGER,
    start_month TEXT,
    end_month   TEXT,
    confidence  REAL NOT NULL DEFAULT 1.0
);
CREATE TABLE IF NOT EXISTS bundle_facets (
    bundle_id   TEXT NOT NULL,
    dimension   TEXT NOT NULL,
    value       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bundles_doc ON bundles (doc_id);
CREATE INDEX IF NOT EXISTS idx_bundle_facets ON bundle_facets (dimension, value);
"""


class SQLiteGraphStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(path))
        self._conn.executescript(_SCHEMA)

    # --- Pipeline B: entities + mention edges --------------------------------

    def upsert_entities(self, entities: list[Entity]) -> None:
        self._conn.executemany(
            "INSERT INTO entities (canonical_name, type, aliases, confidence) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT (canonical_name, type) DO UPDATE SET "
            "confidence = MAX(confidence, excluded.confidence)",
            [
                (e.canonical_name, e.type, json.dumps(list(e.aliases)), e.confidence)
                for e in entities
            ],
        )
        self._conn.commit()

    def add_mentions(self, mentions: list[EntityMention]) -> None:
        self._conn.executemany(
            "INSERT INTO mentions (doc_id, canonical_name, type, start, end, confidence) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(m.doc_id, m.canonical_name, m.type, m.start, m.end, m.confidence) for m in mentions],
        )
        self._conn.commit()

    def docs_with(
        self, type_: str, values: set[str], min_confidence: float = 0.0
    ) -> dict[str, float]:
        """doc_id -> best mention confidence, for docs mentioning any of `values`."""
        if not values:
            return {}
        placeholders = ", ".join("?" for _ in values)
        rows = self._conn.execute(
            f"SELECT doc_id, MAX(confidence) FROM mentions "
            f"WHERE type = ? AND LOWER(canonical_name) IN ({placeholders}) "
            f"AND confidence >= ? GROUP BY doc_id",
            (type_, *[v.lower() for v in values], min_confidence),
        ).fetchall()
        return {doc_id: conf for doc_id, conf in rows}

    def dimensions_known(self, doc_id: str) -> set[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT type FROM mentions WHERE doc_id = ?", (doc_id,)
        ).fetchall()
        return {r[0] for r in rows}

    def mentions_for_doc(self, doc_id: str) -> list[tuple[str, str, int, int, float]]:
        """(canonical_name, type, start, end, confidence) rows for a doc's mentions."""
        rows = self._conn.execute(
            "SELECT canonical_name, type, start, end, confidence FROM mentions WHERE doc_id = ?",
            (doc_id,),
        ).fetchall()
        return [(n, t, s, e, c) for n, t, s, e, c in rows]

    def entities_for_doc(self, doc_id: str) -> list[tuple[str, str, float]]:
        """(canonical_name, type, best confidence) triples mentioned by a doc."""
        rows = self._conn.execute(
            "SELECT canonical_name, type, MAX(confidence) FROM mentions "
            "WHERE doc_id = ? GROUP BY canonical_name, type",
            (doc_id,),
        ).fetchall()
        return [(name, type_, conf) for name, type_, conf in rows]

    # --- Binding: facet bundles + aggregation (DECISIONS 0011) ---------------

    def add_bundles(self, bundles: list[FacetBundle]) -> None:
        self._conn.executemany(
            "INSERT OR REPLACE INTO bundles "
            "(bundle_id, doc_id, start, end, months, start_month, end_month, confidence) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    b.bundle_id,
                    b.doc_id,
                    b.start,
                    b.end,
                    b.months,
                    b.start_month,
                    b.end_month,
                    b.confidence,
                )
                for b in bundles
            ],
        )
        self._conn.executemany(
            "INSERT INTO bundle_facets (bundle_id, dimension, value) VALUES (?, ?, ?)",
            [(b.bundle_id, d, v) for b in bundles for d, v in b.facets],
        )
        self._conn.commit()

    def _binding_clause(self, bound_with: tuple[tuple[str, str], ...]) -> tuple[str, list[str]]:
        """SQL requiring every bound facet to sit on the SAME bundle.

        This is the whole point: an EXISTS per facet against a shared bundle_id means
        'python AND fintech on one episode', not 'python somewhere AND fintech somewhere'.
        """
        clauses, params = [], []
        for dim, val in bound_with:
            clauses.append(
                " AND EXISTS (SELECT 1 FROM bundle_facets bf WHERE bf.bundle_id = b.bundle_id "
                "AND bf.dimension = ? AND LOWER(bf.value) = ?)"
            )
            params.extend([dim, val.lower()])
        return "".join(clauses), params

    def months_per_doc(
        self,
        dimension: str,
        value: str,
        *,
        bound_with: tuple[tuple[str, str], ...] = (),
        per_group: str | None = None,
    ) -> dict[str, int]:
        """doc_id -> summed months of bundles carrying (dimension, value).

        With `per_group` (e.g. "Employer") the sum is computed per group value and the
        LARGEST group is returned per doc - that is what "at a single employer" means,
        and it is the query the binding distractors are designed to separate.
        """
        bind_sql, bind_params = self._binding_clause(bound_with)
        where = (
            "WHERE EXISTS (SELECT 1 FROM bundle_facets f WHERE f.bundle_id = b.bundle_id "
            "AND f.dimension = ? AND LOWER(f.value) = ?)" + bind_sql
        )
        if per_group is None:
            rows = self._conn.execute(
                f"SELECT b.doc_id, SUM(COALESCE(b.months, 0)) FROM bundles b {where} "
                "GROUP BY b.doc_id",
                [dimension, value.lower(), *bind_params],
            ).fetchall()
            return {doc_id: int(total or 0) for doc_id, total in rows}
        rows = self._conn.execute(
            "SELECT b.doc_id, g.value, SUM(COALESCE(b.months, 0)) FROM bundles b "
            "JOIN bundle_facets g ON g.bundle_id = b.bundle_id AND g.dimension = ? "
            f"{where} GROUP BY b.doc_id, g.value",
            [per_group, dimension, value.lower(), *bind_params],
        ).fetchall()
        best: dict[str, int] = {}
        for doc_id, _group, total in rows:
            best[doc_id] = max(best.get(doc_id, 0), int(total or 0))
        return best

    def earliest_use(
        self, dimension: str, value: str, *, bound_with: tuple[tuple[str, str], ...] = ()
    ) -> dict[str, str]:
        """doc_id -> earliest start_month of a bundle carrying (dimension, value)."""
        bind_sql, bind_params = self._binding_clause(bound_with)
        rows = self._conn.execute(
            "SELECT b.doc_id, MIN(b.start_month) FROM bundles b "
            "WHERE EXISTS (SELECT 1 FROM bundle_facets f WHERE f.bundle_id = b.bundle_id "
            "AND f.dimension = ? AND LOWER(f.value) = ?)"
            + bind_sql
            + " AND b.start_month IS NOT NULL GROUP BY b.doc_id",
            [dimension, value.lower(), *bind_params],
        ).fetchall()
        return {doc_id: earliest for doc_id, earliest in rows if earliest}

    def bundle_spans(
        self,
        dimension: str,
        value: str,
        *,
        bound_with: tuple[tuple[str, str], ...] = (),
        docs: set[str] | None = None,
    ) -> dict[str, tuple[int, int]]:
        """doc_id -> the (start, end) of its longest matching bundle.

        Composition needs an *offset* as well as a verdict once the bundle store is a
        candidate source rather than only a re-ranker: knowing that a document qualifies
        is no use if there is no way to point at the span that makes it qualify. The
        longest bundle is chosen because duration is what the aggregate is summing, so
        it is the span most likely to carry the evidence a reader wants.
        """
        bind_sql, bind_params = self._binding_clause(bound_with)
        rows = self._conn.execute(
            "SELECT b.doc_id, b.start, b.end FROM bundles b "
            "WHERE EXISTS (SELECT 1 FROM bundle_facets f WHERE f.bundle_id = b.bundle_id "
            "AND f.dimension = ? AND LOWER(f.value) = ?)" + bind_sql,
            [dimension, value.lower(), *bind_params],
        ).fetchall()
        best: dict[str, tuple[int, int]] = {}
        for doc_id, start, end in rows:
            if docs is not None and doc_id not in docs:
                continue
            current = best.get(doc_id)
            if current is None or (end - start) > (current[1] - current[0]):
                best[doc_id] = (int(start), int(end))
        return best

    def bundle_count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM bundles").fetchone()[0])

    # --- Temporal design: chunk-to-chunk relationship edges ------------------

    def add_chunk_edges(self, edges: list[tuple[str, str, str, str, float, str | None]]) -> None:
        """Rows of (source_chunk_id, target_chunk_id, edge_kind, edge_type, weight,
        rationale)."""
        self._conn.executemany(
            "INSERT INTO chunk_edges "
            "(source_chunk_id, target_chunk_id, edge_kind, edge_type, weight, rationale) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            edges,
        )
        self._conn.commit()

    def edges_from(self, chunk_id: str) -> list[tuple[str, str, str, float]]:
        """(target_chunk_id, edge_kind, edge_type, weight) for edges out of a chunk."""
        rows = self._conn.execute(
            "SELECT target_chunk_id, edge_kind, edge_type, weight "
            "FROM chunk_edges WHERE source_chunk_id = ?",
            (chunk_id,),
        ).fetchall()
        return [(t, kind, type_, w) for t, kind, type_, w in rows]

    def close(self) -> None:
        self._conn.close()
