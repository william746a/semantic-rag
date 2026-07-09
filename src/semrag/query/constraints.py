"""Q2: typed categorical constraints from the query, via the controlled vocab.

Deterministic and auditable: scan the query for vocabulary surface forms; each match
becomes a QueryConstraint on that term's dimension. A gate marker in the query
("must have", "required", ...) upgrades constraints to gates - otherwise everything
is a preference, honoring the soft-over-hard bias (DECISIONS 0008). An LLM
constraint extractor can replace this behind the same QueryClassifier seam.
"""

from __future__ import annotations

import re

from semrag.domains.vocab import Vocabulary
from semrag.interfaces import QueryConstraint

_GATE_MARKER = re.compile(
    r"\b(must have|must-have|required|non-negotiable|only (?:show|consider|include))\b",
    re.IGNORECASE,
)


def extract_constraints(query: str, vocab: Vocabulary) -> tuple[QueryConstraint, ...]:
    gate = bool(_GATE_MARKER.search(query))
    out: list[QueryConstraint] = []
    seen: set[tuple[str, str]] = set()
    for term in vocab.terms:
        for form in term.all_forms():
            if re.search(rf"(?<![\w.]){re.escape(form)}(?![\w-])", query, re.IGNORECASE):
                key = (term.dimension, term.canonical)
                if key not in seen:
                    seen.add(key)
                    out.append(
                        QueryConstraint(
                            raw=form,
                            dimension=term.dimension,
                            value=term.canonical,
                            kind="gate" if gate else "preference",
                        )
                    )
                break
    return tuple(out)
