"""Q1/Q2 (retrieval side): heuristic query -> rhetorical role classifier.

Mandatory so the role_aware experiment genuinely exploits roles (DECISIONS 0007).
An LLM classifier can replace this behind the QueryClassifier interface.
"""

from __future__ import annotations

from semrag.domains import DomainAdapter
from semrag.domains.vocab import Vocabulary
from semrag.interfaces import QueryIntent
from semrag.query.constraints import extract_constraints


class HeuristicQueryClassifier:
    def __init__(self, domain: DomainAdapter, vocab: Vocabulary | None = None) -> None:
        self._domain = domain
        self._vocab = vocab

    def classify(self, query: str) -> QueryIntent:
        roles: list[str] = []
        for rule in self._domain.query_role_rules:
            if rule.pattern.search(query) and rule.tag not in roles:
                roles.append(rule.tag)
        constraints = extract_constraints(query, self._vocab) if self._vocab else ()
        return QueryIntent(raw=query, roles=tuple(roles), free_text=query, constraints=constraints)
