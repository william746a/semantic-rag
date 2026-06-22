"""Domain adapters: closed rhetorical tagsets + heuristic rules per doc_type.

The core pipeline is domain-agnostic; a DomainAdapter supplies the closed rhetorical
tag set, the heuristic annotation rules, and the query->role rules. Categorical
dimensions are declared here too (consumed by the deferred Pipeline B).
"""

from semrag.domains.base import DomainAdapter, Rule, get_domain

__all__ = ["DomainAdapter", "Rule", "get_domain"]
