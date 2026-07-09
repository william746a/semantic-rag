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
