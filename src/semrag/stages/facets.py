"""B4 (binding): extract FacetBundles — spans whose facets are bound to each other.

The unit is one experience bullet, because that is the span over which a duration, an
employer, a domain and a set of technologies genuinely co-refer:

    - Staff Engineer at PayRail (payments), 2019-03 to 2024-01: led the settlement
      service migration to a sharded Postgres design in Python, ...

That bullet is one employment episode. Every technology named inside it was used *at
that employer* for *that interval* — which is exactly the binding an `EntityMention`
cannot express, since it only records that the document mentions Python somewhere and
PayRail somewhere (MISSION section 2, DECISIONS 0011).

Bundles are read from the raw source rather than the structural skeleton: a wrapped
bullet spans several parser leaves, and the episode is the whole bullet.
"""

from __future__ import annotations

import re

from semrag.domains.vocab import Vocabulary
from semrag.model import Document, FacetBundle, new_id

# "- Staff Engineer at PayRail (payments), 2019-03 to 2024-01:"
_BULLET = re.compile(
    r"^- (?P<head>.*?\bat\s+(?P<employer>[A-Z][A-Za-z0-9]*(?:\s[A-Z][A-Za-z0-9]*)*)\s+"
    r"\((?P<domain>[a-z][a-z\- ]*)\),\s*"
    r"(?P<start>\d{4}-\d{2})\s+to\s+(?P<end>\d{4}-\d{2}))\s*:",
    re.MULTILINE,
)

_EMPLOYER_CONF = 0.85
_TECH_CONF = 0.9


def _months_between(start: str, end: str) -> int:
    ys, ms = (int(p) for p in start.split("-"))
    ye, me = (int(p) for p in end.split("-"))
    return max((ye - ys) * 12 + (me - ms), 0)


class BundleExtractor:
    """Emit one FacetBundle per dated experience bullet."""

    def __init__(self, vocab: Vocabulary) -> None:
        self._vocab = vocab

    def extract(self, doc: Document) -> list[FacetBundle]:
        text = doc.source_text
        matches = list(_BULLET.finditer(text))
        bundles: list[FacetBundle] = []
        for i, m in enumerate(matches):
            # The episode runs to the next dated bullet, or to the next blank-line
            # block boundary, whichever comes first.
            hard_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            block_end = text.find("\n\n", m.end())
            end = min(hard_end, block_end if block_end != -1 else hard_end)
            body = text[m.start() : end]

            facets: list[tuple[str, str]] = [("Employer", m.group("employer"))]
            hint = self._vocab.normalize(m.group("domain"), "Domain")
            if hint is not None:
                facets.append(("Domain", hint.canonical))
            # Every controlled-vocab term named INSIDE this bullet is bound to it.
            for term in self._vocab.terms:
                if term.dimension == "Domain":
                    continue
                for form in term.all_forms():
                    if re.search(rf"(?<![\w.]){re.escape(form)}(?![\w-])", body, re.IGNORECASE):
                        pair = (term.dimension, term.canonical)
                        if pair not in facets:
                            facets.append(pair)
                        break

            bundles.append(
                FacetBundle(
                    bundle_id=new_id("bnd"),
                    doc_id=doc.doc_id,
                    start=m.start(),
                    end=end,
                    facets=tuple(facets),
                    months=_months_between(m.group("start"), m.group("end")),
                    start_month=m.group("start"),
                    end_month=m.group("end"),
                    confidence=_EMPLOYER_CONF,
                )
            )
        return bundles
