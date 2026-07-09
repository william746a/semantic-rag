"""Layer 1 of the temporal design: temporally-anchored chunking metadata.

Runs after the chunker: stamps each chunk with the document timestamp (from YAML
front-matter or an early `Date:` line), event timestamps referenced inside the chunk
(regex; an LLM fallback can slot in behind the same interface), and intra-document
sequence with predecessor/successor links. Degrades gracefully when a document
carries no temporal metadata (temporal design section 10): chunks simply get no
TemporalMeta timestamps and downstream stages skip temporal expansion for them.
"""

from __future__ import annotations

import re
from datetime import datetime

from semrag.model import Chunk, Document, TemporalMeta

# Front-matter `date: 2023-05-01` or a `Date: 2023-05-01` line near the top.
_DOC_DATE = re.compile(r"^date:\s*(\d{4}-\d{2}-\d{2})\s*$", re.IGNORECASE | re.MULTILINE)

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
# "March 2023" / "March 14, 2023"
_MONTH_YEAR = re.compile(rf"\b({_MONTHS})\s+(?:(\d{{1,2}}),\s*)?(\d{{4}})\b", re.IGNORECASE)
_MONTH_INDEX = {m: i + 1 for i, m in enumerate(_MONTHS.split("|"))}


def doc_timestamp_of(doc: Document) -> datetime | None:
    head = doc.source_text[:400]
    m = _DOC_DATE.search(head)
    if m:
        return _parse_iso(m.group(1))
    return None


def event_times_of(text: str) -> tuple[datetime, ...]:
    times: list[datetime] = []
    for m in _ISO.finditer(text):
        ts = _parse_iso(m.group(0))
        if ts is not None:
            times.append(ts)
    for m in _MONTH_YEAR.finditer(text):
        month = _MONTH_INDEX[m.group(1).lower()]
        day = int(m.group(2)) if m.group(2) else 1
        try:
            times.append(datetime(int(m.group(3)), month, day))
        except ValueError:
            continue
    return tuple(sorted(set(times)))


class Temporalizer:
    def annotate(self, doc: Document, chunks: list[Chunk]) -> list[Chunk]:
        doc_ts = doc_timestamp_of(doc)
        ordered = sorted(chunks, key=lambda c: c.text_ref.start)
        total = len(ordered)
        out: list[Chunk] = []
        for i, c in enumerate(ordered):
            out.append(
                c.model_copy(
                    update={
                        "temporal": TemporalMeta(
                            doc_timestamp=doc_ts,
                            event_timestamps=event_times_of(doc.text_of(c.text_ref)),
                            intra_doc_sequence=i,
                            intra_doc_total=total,
                            predecessor_id=ordered[i - 1].chunk_id if i > 0 else None,
                            successor_id=ordered[i + 1].chunk_id if i < total - 1 else None,
                        )
                    }
                )
            )
        return out


def _parse_iso(raw: str) -> datetime | None:
    try:
        return datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        return None
