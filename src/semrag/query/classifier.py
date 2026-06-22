"""Q1/Q2 (retrieval side): heuristic query -> rhetorical role classifier.

Mandatory so the role_aware experiment genuinely exploits roles (DECISIONS 0007).
An LLM classifier can replace this behind the QueryClassifier interface.
"""

from __future__ import annotations

from semrag.domains import DomainAdapter
from semrag.interfaces import QueryIntent


class HeuristicQueryClassifier:
    def __init__(self, domain: DomainAdapter) -> None:
        self._domain = domain

    def classify(self, query: str) -> QueryIntent:
        roles: list[str] = []
        for rule in self._domain.query_role_rules:
            if rule.pattern.search(query) and rule.tag not in roles:
                roles.append(rule.tag)
        return QueryIntent(raw=query, roles=tuple(roles), free_text=query)
