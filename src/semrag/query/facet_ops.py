"""Q2 (composition): read aggregation operators out of a query.

A compositional need constrains one facet and aggregates another — "five or more years
of python", "the most kubernetes experience", "python for three years at a single
fintech employer". Similarity search cannot express any of that, and metadata filtering
cannot express the *binding* ("at a single fintech employer" is a property of one
employment episode, not of the document).

Deterministic and auditable, matching `extract_constraints`: scan for a quantity, an
aggregation verb and a grouping phrase, attach them to the vocabulary term the query
names, and bind any other vocabulary term found alongside it.
"""

from __future__ import annotations

import re
from typing import Literal

from semrag.domains.vocab import Vocabulary
from semrag.interfaces import QueryConstraint

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_YEARS = re.compile(
    r"\b(?P<n>\d+|" + "|".join(_WORD_NUMBERS) + r")\s*(?:\+|or more|or longer)?\s*years?\b",
    re.IGNORECASE,
)
_SINGLE_GROUP = re.compile(r"\bat (?:a|one) (?:single |same )?employer\b", re.IGNORECASE)
_MOST = re.compile(r"\b(?:the most|most|longest|greatest)\b", re.IGNORECASE)
_BEFORE = re.compile(r"\bbefore\s+(?P<year>\d{4})\b", re.IGNORECASE)
# "at a single FINTECH employer" - the domain qualifies the employer, so it binds.
_BOUND_DOMAIN = re.compile(
    r"\bat (?:a|one) (?:single |same )?(?P<domain>[a-z\-]+) employer\b", re.IGNORECASE
)


def _years(query: str) -> int | None:
    m = _YEARS.search(query)
    if m is None:
        return None
    raw = m.group("n").lower()
    return int(raw) if raw.isdigit() else _WORD_NUMBERS.get(raw)


def extract_facet_ops(query: str, vocab: Vocabulary) -> tuple[QueryConstraint, ...]:
    """Compositional constraints, or () when the query asks for no aggregation."""
    years = _years(query)
    wants_max = bool(_MOST.search(query))
    before = _BEFORE.search(query)
    if years is None and not wants_max and before is None:
        return ()

    # Which vocabulary terms does the query name? The first non-Domain term is the
    # subject of the aggregation; Domain terms bind to it.
    named: list[tuple[str, str]] = []
    for term in vocab.terms:
        for form in term.all_forms():
            if re.search(rf"(?<![\w.]){re.escape(form)}(?![\w-])", query, re.IGNORECASE):
                named.append((term.dimension, term.canonical))
                break
    subject = next((p for p in named if p[0] != "Domain"), None)
    if subject is None:
        return ()

    bound: list[tuple[str, str]] = [p for p in named if p[0] == "Domain"]
    per_group = "Employer" if (_SINGLE_GROUP.search(query) or _BOUND_DOMAIN.search(query)) else None

    dimension, value = subject
    op: Literal["match", "sum_at_least", "max", "before"]
    months: int | None
    before_month: str | None
    if before is not None:
        op, months, before_month = "before", None, f"{before.group('year')}-01"
    elif wants_max and years is None:
        op, months, before_month = "max", None, None
    else:
        op, months, before_month = "sum_at_least", (years or 0) * 12, None

    return (
        QueryConstraint(
            raw=query,
            axis="composition",
            dimension=dimension,
            value=value,
            kind="preference",  # soft over hard (DECISIONS 0008): never drop on absence
            op=op,
            months=months,
            before_month=before_month,
            per_group=per_group,
            bound_with=tuple(bound),
        ),
    )
