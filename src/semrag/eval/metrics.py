"""Retrieval metrics.

Doc-level (binary relevance over a ranked, deduplicated doc-id list): recall@k,
reciprocal rank, nDCG. Role-level (eval-design section 5): role precision/recall over
the retrieved chunks' rhetorical roles, classifier axis-decomposition accuracy, and
token-level span F1 against gold evidence texts.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

_TOKEN = re.compile(r"[a-z0-9]+")


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = set(ranked[:k])
    return len(top & relevant) / len(relevant)


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    for i, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    dcg = 0.0
    for i, doc_id in enumerate(ranked[:k], start=1):
        if doc_id in relevant:
            dcg += 1.0 / math.log2(i + 1)
    ideal_hits = min(len(relevant), k)
    if ideal_hits == 0:
        return 0.0
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg


# --- Role-targeted metrics (eval-design section 5) -----------------------------


def role_precision(retrieved_roles: Sequence[tuple[str, ...]], gold_roles: set[str]) -> float:
    """Fraction of retrieved chunks carrying at least one requested role."""
    if not gold_roles or not retrieved_roles:
        return 0.0
    hits = sum(1 for roles in retrieved_roles if gold_roles & set(roles))
    return hits / len(retrieved_roles)


def role_recall(retrieved_roles: Sequence[tuple[str, ...]], gold_roles: set[str]) -> float:
    """Fraction of requested roles covered by at least one retrieved chunk."""
    if not gold_roles:
        return 0.0
    covered = set().union(*(set(r) for r in retrieved_roles)) if retrieved_roles else set()
    return len(gold_roles & covered) / len(gold_roles)


def classifier_accuracy(predicted: Sequence[str], gold: Sequence[str]) -> float:
    """Jaccard overlap between the classifier's role decomposition and gold roles.

    Scored separately from retrieval so a miss caused by misclassification is
    distinguishable from a miss caused by the index (eval-design section 4.2).
    """
    p, g = set(predicted), set(gold)
    if not p and not g:
        return 1.0
    union = p | g
    return len(p & g) / len(union)


def token_f1(retrieved_text: str, gold_texts: Sequence[str]) -> float:
    """Bag-of-token F1 between retrieved context and gold evidence spans."""
    retrieved = _TOKEN.findall(retrieved_text.lower())
    gold = _TOKEN.findall(" ".join(gold_texts).lower())
    if not retrieved or not gold:
        return 0.0
    retrieved_counts: dict[str, int] = {}
    for t in retrieved:
        retrieved_counts[t] = retrieved_counts.get(t, 0) + 1
    gold_counts: dict[str, int] = {}
    for t in gold:
        gold_counts[t] = gold_counts.get(t, 0) + 1
    overlap = sum(min(c, gold_counts.get(t, 0)) for t, c in retrieved_counts.items())
    if overlap == 0:
        return 0.0
    precision = overlap / len(retrieved)
    recall = overlap / len(gold)
    return 2 * precision * recall / (precision + recall)
