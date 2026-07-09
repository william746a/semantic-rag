"""Incidents adapter: dated incident reports (the temporal design's worked example,
appendix A: "How has our handling of database failover incidents evolved?")."""

from __future__ import annotations

from semrag.domains.base import DomainAdapter, Rule, register

INCIDENTS = register(
    DomainAdapter(
        name="incidents",
        rhetorical_tags=(
            "Impact",  # user/business effect ("checkout errors for 32 minutes")
            "RootCause",  # the causal finding
            "Remediation",  # what was changed/introduced afterwards
            "Timeline",  # dated sequence of events
            "Claim",  # anything else
        ),
        default_tag="Claim",
        annotation_rules=(
            Rule.of(
                r"\b(users|customers|error rate|downtime|degraded|unavailable)\b", "Impact", 0.7
            ),
            Rule.of(r"\b(root cause|caused by|due to|traced to|misconfigur)\b", "RootCause", 0.8),
            Rule.of(
                r"\b(introduced|remediat|going forward|action item|we (?:now|will)|added)\b",
                "Remediation",
                0.7,
            ),
            Rule.of(r"^\s*-\s*\d{4}-\d{2}-\d{2}", "Timeline", 0.85),
        ),
        query_role_rules=(
            Rule.of(r"\b(impact|affected|how bad|downtime)\b", "Impact", 0.7),
            Rule.of(r"\b(why|cause|caused|root cause)\b", "RootCause", 0.7),
            Rule.of(r"\b(fix|remediat|introduce|prevent|improve|mitigat)\b", "Remediation", 0.7),
            Rule.of(r"\b(when|timeline|sequence|order of events)\b", "Timeline", 0.6),
        ),
        categorical_dimensions=("Component",),
    )
)
