"""Q1/Q2 (retrieval side): LLM-backed query -> rhetorical role classifier.

Drop-in for HeuristicQueryClassifier behind the QueryClassifier protocol
(DECISIONS 0007 - query-side classification is mandatory and the highest-risk
component; this replaces regex rules with the LLM's read of the query).
"""

from __future__ import annotations

import structlog

from semrag.domains import DomainAdapter
from semrag.domains.vocab import Vocabulary
from semrag.interfaces import QueryIntent
from semrag.llm import LLMClient
from semrag.query.constraints import extract_constraints

log = structlog.get_logger(__name__)

_SYSTEM = (
    "You classify search queries for a role-aware retrieval system. Given a query and "
    "a closed set of rhetorical role tags, decide which roles (zero or more) the query "
    "is explicitly asking for, and restate the residual semantic intent as free text "
    "for the embedding search. Only include a role when the query genuinely targets "
    'that kind of passage. Reply with ONLY JSON: {"roles": ["<Tag>", ...], '
    '"free_text": "..."}.'
)

# FINDINGS §2.6: the model-backed classifier is 4.5x more accurate than the heuristic and
# loses on both retrieval metrics, because it names a role on 19 of the 21 queries whose
# correct answer is "none". A role it should not have asked for boosts the wrong chunks;
# the heuristic's timidity was protective. Abstention recovers +0.070 of the -0.084 loss.
# The instruction is stated as a preference for the empty list rather than as a warning,
# because a warning still leaves "name your best guess" as the default reading.
_ABSTENTION = (
    " Most queries target NO role: they name a person, a technology, a company or a "
    "topic, and any passage about it will do. An empty list is the correct, expected "
    "answer for those, and is strictly better than a plausible guess - a wrong role "
    "actively demotes the right passages. Return a role ONLY when the query names the "
    "kind of passage it wants, not merely a subject it is about. When in doubt, return "
    '"roles": [].'
)


class LLMQueryClassifier:
    def __init__(
        self,
        domain: DomainAdapter,
        llm: LLMClient,
        vocab: Vocabulary | None = None,
        *,
        abstain: bool = False,
    ) -> None:
        self._domain = domain
        self._llm = llm
        self._vocab = vocab
        self._abstain = abstain
        # Reported so a run cannot claim the abstention prompt while never abstaining.
        self.classified = 0
        self.abstained = 0

    @property
    def abstention_rate(self) -> float:
        return self.abstained / self.classified if self.classified else 0.0

    def classify(self, query: str) -> QueryIntent:
        tags = ", ".join(self._domain.rhetorical_tags)
        prompt = f"Domain: {self._domain.name}\nClosed role set: {tags}\nQuery: {query}"
        system = _SYSTEM + _ABSTENTION if self._abstain else _SYSTEM
        raw = self._llm.complete_json(prompt, system=system)

        roles: list[str] = []
        free_text = query
        if isinstance(raw, dict):
            allowed = set(self._domain.rhetorical_tags)
            raw_roles = raw.get("roles", [])
            if isinstance(raw_roles, list):
                for tag in raw_roles:
                    if tag in allowed and tag not in roles:
                        roles.append(str(tag))
                    elif tag not in allowed:
                        log.warning("llm_classifier_unknown_tag", tag=tag)
            ft = raw.get("free_text")
            if isinstance(ft, str) and ft.strip():
                free_text = ft.strip()
        else:
            log.warning("llm_classifier_bad_payload", type=type(raw).__name__)
        # An empty list is a decision, not a failure: it is what the abstention prompt
        # asks for on the ~40% of queries whose answer is "none". Nothing falls back to
        # the heuristic rules here - a fallback would reinstate exactly the over-firing
        # abstention exists to remove.
        self.classified += 1
        if not roles:
            self.abstained += 1
            log.debug("llm_classifier_abstained", query=query[:80])

        # Categorical constraints come from the deterministic vocab scan (auditable);
        # the LLM owns the rhetorical axis + residual intent.
        constraints = extract_constraints(query, self._vocab) if self._vocab else ()
        return QueryIntent(
            raw=query, roles=tuple(roles), free_text=free_text, constraints=constraints
        )
