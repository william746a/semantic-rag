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


class LLMQueryClassifier:
    def __init__(
        self, domain: DomainAdapter, llm: LLMClient, vocab: Vocabulary | None = None
    ) -> None:
        self._domain = domain
        self._llm = llm
        self._vocab = vocab

    def classify(self, query: str) -> QueryIntent:
        tags = ", ".join(self._domain.rhetorical_tags)
        prompt = f"Domain: {self._domain.name}\nClosed role set: {tags}\nQuery: {query}"
        raw = self._llm.complete_json(prompt, system=_SYSTEM)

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
        # Categorical constraints come from the deterministic vocab scan (auditable);
        # the LLM owns the rhetorical axis + residual intent.
        constraints = extract_constraints(query, self._vocab) if self._vocab else ()
        return QueryIntent(
            raw=query, roles=tuple(roles), free_text=free_text, constraints=constraints
        )
