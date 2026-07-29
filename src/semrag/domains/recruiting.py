"""Recruiting adapter: resumes + job descriptions (the handoff's running example)."""

from __future__ import annotations

from semrag.domains.base import DomainAdapter, Rule, register

RECRUITING = register(
    DomainAdapter(
        name="recruiting",
        rhetorical_tags=(
            "Evidence",  # a concrete accomplishment / fact ("reduced latency 40%")
            "Skill",  # a tech/tool/skill statement
            "Requirement",  # JD must-have / responsibility
            "Summary",  # candidate or role summary / objective
            "Claim",  # an unquantified assertion
        ),
        default_tag="Claim",
        annotation_rules=(
            # Quantified accomplishments read as Evidence.
            Rule.of(r"\b\d+%|\b\d+\s*(x|years|yrs|users|ms|requests|qps)\b", "Evidence", 0.8),
            Rule.of(
                r"\b(reduced|increased|improved|led|built|shipped|migrated|scaled)\b",
                "Evidence",
                0.65,
            ),
            Rule.of(
                r"\b(proficient|experience with|skilled in|expert in|familiar with)\b",
                "Skill",
                0.7,
            ),
            Rule.of(
                r"\b(required|must have|responsib|you will|we are looking)\b",
                "Requirement",
                0.75,
            ),
            Rule.of(r"\b(summary|objective|profile)\b", "Summary", 0.7),
        ),
        query_role_rules=(
            Rule.of(
                r"\b(achieve|accomplish|impact|results|track record|delivered)\b",
                "Evidence",
                0.7,
            ),
            Rule.of(r"\b(skill|tech|stack|tool|language|framework|proficien)\b", "Skill", 0.7),
            Rule.of(r"\b(require|must have|need|looking for|responsib)\b", "Requirement", 0.7),
            Rule.of(r"\b(summary|overview|who is|profile)\b", "Summary", 0.6),
        ),
        categorical_dimensions=("Employer", "Domain", "TechStack"),
        # A bullet that names a known technology demonstrates Skill even when it only
        # declares Evidence ("sharded Postgres design, p99 -42%"). Without this the
        # Skill rule fires solely on declarative "proficient in ..." language, which in
        # this corpus lives in a separate section from the accomplishments - so no chunk
        # is ever both Skill and Evidence, which is precisely what the A3 bucket asks for.
        mention_role="Skill",
        mention_dimension="TechStack",
    )
)
