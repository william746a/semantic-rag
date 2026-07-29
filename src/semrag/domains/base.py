from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rule:
    """A compiled regex -> rhetorical tag mapping with a confidence."""

    pattern: re.Pattern[str]
    tag: str
    confidence: float = 0.7

    @classmethod
    def of(cls, pattern: str, tag: str, confidence: float = 0.7) -> Rule:
        return cls(re.compile(pattern, re.IGNORECASE), tag, confidence)


@dataclass(frozen=True)
class DomainAdapter:
    """Per-doc_type configuration. Dimensions are closed; categorical values are open."""

    name: str
    rhetorical_tags: tuple[str, ...]
    default_tag: str
    annotation_rules: tuple[Rule, ...]
    query_role_rules: tuple[Rule, ...]
    categorical_dimensions: tuple[str, ...] = field(default=())
    # Demonstrated-vs-declared roles. Lexical rules detect role *declarations*
    # ("proficient in X"); a passage can also *demonstrate* a role by naming a known
    # entity of some dimension ("sharded Postgres design, p99 -42%" demonstrates Skill
    # while declaring Evidence). Setting both fields lets the annotator emit that second
    # role, which is what makes a chunk multi-role. Opt-in and ablatable: the annotator
    # only uses it when handed a vocabulary. This does NOT make categorical values into
    # rhetorical tags (a rejected alternative) - the mention is evidence for a closed
    # rhetorical tag, and Pipeline B remains the only home for the values themselves.
    mention_role: str | None = None
    mention_dimension: str | None = None

    def validate(self) -> None:
        allowed = set(self.rhetorical_tags)
        for rule in self.annotation_rules:
            if rule.tag not in allowed:
                raise ValueError(f"{self.name}: annotation tag {rule.tag!r} not in closed set")
        for rule in self.query_role_rules:
            if rule.tag not in allowed:
                raise ValueError(f"{self.name}: query tag {rule.tag!r} not in closed set")
        if self.default_tag not in allowed:
            raise ValueError(f"{self.name}: default_tag {self.default_tag!r} not in closed set")
        if (self.mention_role is None) != (self.mention_dimension is None):
            raise ValueError(f"{self.name}: mention_role and mention_dimension are set together")
        if self.mention_role is not None and self.mention_role not in allowed:
            raise ValueError(f"{self.name}: mention_role {self.mention_role!r} not in closed set")
        if (
            self.mention_dimension is not None
            and self.mention_dimension not in self.categorical_dimensions
        ):
            raise ValueError(
                f"{self.name}: mention_dimension {self.mention_dimension!r} "
                "not in categorical_dimensions"
            )


_REGISTRY: dict[str, DomainAdapter] = {}


def register(adapter: DomainAdapter) -> DomainAdapter:
    adapter.validate()
    _REGISTRY[adapter.name] = adapter
    return adapter


def get_domain(name: str) -> DomainAdapter:
    # Import for side-effect registration on first lookup.
    from semrag.domains import general, incidents, recruiting  # noqa: F401

    if name not in _REGISTRY:
        raise KeyError(f"Unknown domain {name!r}. Known: {sorted(_REGISTRY)}")
    return _REGISTRY[name]
