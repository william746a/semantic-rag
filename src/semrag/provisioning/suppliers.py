"""Suppliers: where provisions come from, and why each one is a candidate.

Two origins are implemented — `retrieved` and `authored` — plus `derived` for the one
non-similarity supplier that already exists in the system (the bundle store's recall path,
DECISIONS 0011 + the 2026-08-02 increment). `tool` and `history` have no source in this
repo and are deliberately absent rather than stubbed.

The `cause` each supplier attaches is the point. PREAMBLE §6.1: "which policy is
responsible for each exclusion? (`cause` is the policy; without it, eviction is
unattributable)" — and the same applies to admission. The lab prototype recorded
`cause="score"` for everything similarity returned, so a document promoted by the
composition join or pulled in by bundle recall was indistinguishable from a top-k
similarity hit. That defeats the ledger's whole purpose, and it is fixed here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from semrag.model import IngestArtifacts
from semrag.provisioning.ledger import Authority, Provision, Stability
from semrag.query.retriever import RetrievalResult


def retrieved_provisions(
    out: RetrievalResult,
    artifacts: IngestArtifacts,
    *,
    need_roles: tuple[str, ...] = (),
) -> list[Provision]:
    """A RetrievalResult -> ranked provisions, each carrying the policy that supplied it.

    Cause precedence, most specific first, because a provision can qualify for several:

    - `recall`     the bundle store supplied it; similarity never returned it at all.
                   This is an `origin="derived"` provision, not a retrieved one — the
                   first non-similarity supplier in the system.
    - `composition` it satisfies the query's aggregate (the CompositionJoin promoted it).
    - `fit`        its role matched the need model, so the role boost applied.
    - `score`      top-k by similarity and nothing else. The residual, never the default.
    """
    recalled = {
        str(a.get("chunk_id")): str(a.get("recalled")) for a in out.audit if a.get("recalled")
    }
    boosted = {str(a.get("chunk_id")) for a in out.audit if a.get("boosted")}
    qualifying: set[str] = set()
    for entry in out.audit:
        if "qualifying" in entry:
            docs = entry["qualifying"]
            if isinstance(docs, list):
                qualifying |= {str(d) for d in docs}
    wanted = set(need_roles)

    provisions: list[Provision] = []
    for hit in out.hits:
        if hit.chunk_id not in artifacts.chunks:
            continue
        chunk = artifacts.chunks[hit.chunk_id]
        text = artifacts.text_of_chunk(hit.chunk_id)
        roles = artifacts.roles_of_chunk(hit.chunk_id)

        if hit.chunk_id in recalled:
            origin, cause = "derived", "recall"
            reason = "supplied by the bundle store; similarity did not return it"
        elif hit.doc_id in qualifying:
            origin, cause = "retrieved", "composition"
            reason = "satisfies the query's aggregate over bound facets"
        elif wanted & set(roles) or hit.chunk_id in boosted:
            origin, cause = "retrieved", "fit"
            reason = "role matched the need model"
        else:
            origin, cause = "retrieved", "score"
            reason = "top-k by similarity"

        provisions.append(
            Provision(
                provision_id=hit.chunk_id,
                origin=origin,  # type: ignore[arg-type]
                doc_id=hit.doc_id,
                start=chunk.text_ref.start,
                end=chunk.text_ref.end,
                text=text,
                role=roles,
                authority="referential",
                stability="task-scoped",
                score=hit.score,
                cost_words=len(text.split()),
                supply_cause=cause,
                supply_reason=reason,
            )
        )
    return provisions


def authored_provisions(
    path: str | Path,
    *,
    priority: float = 0.0,
    authority: Authority = "governing",
    stability: Stability = "invariant",
) -> list[Provision]:
    """Parse an authored context file into provisions, one per blank-line-separated block.

    Addressed by offsets into the file exactly like corpus text, so the standoff invariant
    (DECISIONS 0001/0002) holds across origins. A unified discipline that needed a second
    representation for authored text would have failed before the first measurement.

    `priority` is the score authored provisions carry when the budget is `unified`. The
    default of 0.0 puts them below every retrieved hit, i.e. they are evicted first. That
    is the most favourable possible setting for unification, and it is chosen deliberately:
    it makes the resulting number an upper bound rather than a tuned result.

    `authority="governing"` by default — an instruction file is the one thing in a window
    that is meant to be obeyed rather than consulted. Nothing reads the field yet
    (CP-H3 is unmeasurable against a 0/10 floor), but recording it costs nothing and
    omitting it would quietly re-partition what this module exists to unify.
    """
    path = Path(path)
    source = path.read_text(encoding="utf-8")
    doc_id = path.stem

    annotations = _load_annotations(path)

    provisions: list[Provision] = []
    offset = 0
    for block in source.split("\n\n"):
        stripped = block.strip()
        if not stripped:
            offset += len(block) + 2
            continue
        start = source.index(stripped, offset)
        end = start + len(stripped)
        note = _annotation_for(stripped, annotations)
        provisions.append(
            Provision(
                provision_id=note.get("id") or f"{doc_id}:{start}",
                origin="authored",
                doc_id=doc_id,
                start=start,
                end=end,
                text=stripped,
                role=tuple(note.get("role", ())),
                authority=note.get("authority", authority),
                stability=stability,
                score=priority,
                cost_words=len(stripped.split()),
                supply_cause="authored",
                supply_reason="standing context, admitted by decision rather than by need",
                governs=frozenset(note.get("governs", ())),
            )
        )
        offset = end
    return provisions


def _load_annotations(path: Path) -> list[dict[str, Any]]:
    """Standoff annotations over the authored file, if a sidecar exists.

    The .md is never rewritten (DECISIONS 0001); metadata lives beside it and is addressed
    by an anchor substring. Without a sidecar every block is untyped and governs nothing,
    which makes `typed` admission degrade to admitting no authored context at all — a loud
    failure rather than a silent one.
    """
    sidecar = path.with_suffix(".yaml")
    if not sidecar.is_file():
        return []
    raw = yaml.safe_load(sidecar.read_text(encoding="utf-8")) or {}
    blocks = raw.get("blocks", [])
    return [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []


def _annotation_for(block: str, annotations: list[dict[str, Any]]) -> dict[str, Any]:
    for note in annotations:
        anchor = str(note.get("anchor", ""))
        if anchor and anchor in block:
            return note
    return {}
