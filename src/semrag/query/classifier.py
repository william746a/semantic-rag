"""Q1/Q2 (retrieval side): heuristic query -> rhetorical role classifier.

Mandatory so the role_aware experiment genuinely exploits roles (DECISIONS 0007).
An LLM classifier can replace this behind the QueryClassifier interface.
"""

from __future__ import annotations

from semrag.domains import DomainAdapter
from semrag.domains.vocab import Vocabulary
from semrag.interfaces import QueryConstraint, QueryIntent
from semrag.query.constraints import extract_constraints
from semrag.query.facet_ops import extract_facet_ops


class HeuristicQueryClassifier:
    def __init__(self, domain: DomainAdapter, vocab: Vocabulary | None = None) -> None:
        self._domain = domain
        self._vocab = vocab

    def classify(self, query: str) -> QueryIntent:
        roles: list[str] = []
        for rule in self._domain.query_role_rules:
            if rule.pattern.search(query) and rule.tag not in roles:
                roles.append(rule.tag)
        constraints: tuple[QueryConstraint, ...] = ()
        if self._vocab is not None:
            # Compositional operators are emitted alongside plain categorical
            # constraints; a join that does not understand them ignores them, since
            # they are `kind="preference"` with an op the matcher never inspects.
            constraints = extract_constraints(query, self._vocab) + extract_facet_ops(
                query, self._vocab
            )
        return QueryIntent(raw=query, roles=tuple(roles), free_text=query, constraints=constraints)
