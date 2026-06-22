"""Query path: role classification + retrieval.

The role_aware experiment exploits roles at retrieval (DECISIONS 0007). The
gate/preference join (DECISIONS 0008) is stubbed here as a reserved seam.
"""

from semrag.query.classifier import HeuristicQueryClassifier
from semrag.query.join import PassThroughJoin
from semrag.query.retriever import PlainRetriever, RoleAwareRetriever

__all__ = [
    "HeuristicQueryClassifier",
    "PassThroughJoin",
    "PlainRetriever",
    "RoleAwareRetriever",
]
