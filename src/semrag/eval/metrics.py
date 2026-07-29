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


# --- Chunk-level relevance -----------------------------------------------------
#
# Doc-level metrics cannot see what the A3 bucket is about. A3 asks whether the roles
# a query needs are CO-LOCATED in one retrieval unit; scoring a deduplicated doc-id
# list answers a different question, and on a small corpus at high recall it is close
# to saturated, so a better index cannot move it. These metrics score the ranked
# chunks directly against gold evidence spans (`relevant_texts`), which is the only
# ground truth in the golden set at the granularity the hypothesis is stated in.


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def chunk_relevance(
    retrieved: Sequence[tuple[str, int, int]],
    gold: Sequence[tuple[str, int, int]],
) -> list[bool]:
    """Per-rank flags: does this chunk overlap any gold span in the same document?"""
    return [
        any(
            doc_id == g_doc and _overlaps((start, end), (g_start, g_end))
            for g_doc, g_start, g_end in gold
        )
        for doc_id, start, end in retrieved
    ]


def chunk_ndcg_at_k(flags: Sequence[bool], n_gold: int, k: int) -> float:
    """nDCG over binary chunk relevance. Ideal ranking puts every gold span first."""
    if n_gold <= 0:
        return 0.0
    dcg = sum(1.0 / math.log2(i + 1) for i, hit in enumerate(flags[:k], start=1) if hit)
    ideal_hits = min(n_gold, k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0


def chunk_recall_at_k(
    retrieved: Sequence[tuple[str, int, int]],
    gold: Sequence[tuple[str, int, int]],
    k: int,
) -> float:
    """Fraction of gold spans touched by at least one of the top-k chunks."""
    if not gold:
        return 0.0
    top = list(retrieved[:k])
    covered = sum(
        1
        for g_doc, g_start, g_end in gold
        if any(
            doc_id == g_doc and _overlaps((start, end), (g_start, g_end))
            for doc_id, start, end in top
        )
    )
    return covered / len(gold)


def chunk_precision_at_k(flags: Sequence[bool], k: int) -> float:
    """Fraction of the top-k chunks that touch gold evidence - the dead-weight metric."""
    top = list(flags[:k])
    return (sum(1 for f in top if f) / len(top)) if top else 0.0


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


def kendall_tau(ranked: Sequence[str], gold_order: Sequence[str]) -> float | None:
    """Kendall's tau between retrieval order and gold chronological order.

    Computed over the docs present in both lists; None with fewer than two common
    docs (no pair to order). 1.0 = perfectly chronological, -1.0 = reversed.
    """
    positions = {doc: i for i, doc in enumerate(gold_order)}
    common = [positions[d] for d in ranked if d in positions]
    if len(common) < 2:
        return None
    concordant = discordant = 0
    for i in range(len(common)):
        for j in range(i + 1, len(common)):
            if common[i] < common[j]:
                concordant += 1
            elif common[i] > common[j]:
                discordant += 1
    total = concordant + discordant
    return (concordant - discordant) / total if total else None


def redundancy_rate(ranked_docs: Sequence[str], clusters: Sequence[set[str]]) -> float:
    """Fraction of retrieved docs that duplicate an earlier hit's cluster.

    `clusters` are known near-duplicate doc groups; a doc counts as redundant when
    another member of its cluster already appeared earlier in the ranking.
    """
    if not ranked_docs:
        return 0.0
    cluster_of: dict[str, int] = {}
    for i, cluster in enumerate(clusters):
        for doc in cluster:
            cluster_of[doc] = i
    seen_clusters: set[int] = set()
    seen_docs: set[str] = set()
    redundant = 0
    for doc in ranked_docs:
        if doc in seen_docs:
            continue
        seen_docs.add(doc)
        cid = cluster_of.get(doc)
        if cid is not None:
            if cid in seen_clusters:
                redundant += 1
            seen_clusters.add(cid)
    return redundant / len(seen_docs)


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
