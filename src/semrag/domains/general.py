"""General technical-docs adapter: exercises the structural + rhetorical axes broadly."""

from __future__ import annotations

from semrag.domains.base import DomainAdapter, Rule, register

GENERAL = register(
    DomainAdapter(
        name="general",
        rhetorical_tags=(
            "Definition",
            "ProceduralStep",
            "Caveat",
            "Evidence",
            "Claim",
        ),
        default_tag="Claim",
        annotation_rules=(
            Rule.of(r"\b(is|are|refers to|means|defined as|is called)\b", "Definition", 0.6),
            Rule.of(
                r"^\s*\d+\.|\b(first|next|then|finally|step)\b|\b(run|install|configure|set)\b",
                "ProceduralStep",
                0.65,
            ),
            Rule.of(
                r"\b(note|caveat|warning|caution|however|but|avoid|do not|don't|beware)\b",
                "Caveat",
                0.75,
            ),
            Rule.of(
                r"\b\d+%|\b(benchmark|measured|results|p\d{2}\b|latency|throughput)\b",
                "Evidence",
                0.7,
            ),
        ),
        query_role_rules=(
            # Trailing s?/\w* so a plural query cue fires the same rule as its singular.
            Rule.of(r"\b(what is|defin\w*|meaning of|what are)\b", "Definition", 0.75),
            Rule.of(
                r"\b(how (do|to)|steps?|install\w*|configur\w*|set up|guides?)\b",
                "ProceduralStep",
                0.75,
            ),
            Rule.of(
                r"\b(caveats?|limitations?|risks?|gotchas?|pitfalls?|warnings?|problems?)\b",
                "Caveat",
                0.75,
            ),
            Rule.of(
                r"\b(evidence|benchmarks?|results?|proof|performance|how fast)\b", "Evidence", 0.7
            ),
        ),
        categorical_dimensions=("Topic", "Technology"),
    )
)
