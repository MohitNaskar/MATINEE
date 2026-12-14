"""Ranking metrics — all implemented from scratch, no external ranking libraries.

Each function takes pre-ranked items (sorted by score, train items already excluded)
so they can be tested independently of any scorer.

Binary relevance: an item is relevant if rating >= liked_threshold (usually 4).
Graded relevance: gain = max(0, rating - liked_threshold + 1)  → rating=4 → 1, rating=5 → 2.
"""
from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Primitive helpers
# ---------------------------------------------------------------------------

def _log2(x: int) -> float:
    """log2 for positive integers (cached for small values)."""
    return math.log2(x)


def dcg_at_k(ranked_k: Sequence[int], relevant: set[int]) -> float:
    """Discounted Cumulative Gain (binary relevance) for a pre-ranked top-k list.

    ranked_k: item indices in rank order (index 0 = best)
    relevant: set of relevant item indices
    """
    gain = 0.0
    for rank, item in enumerate(ranked_k):
        if item in relevant:
            gain += 1.0 / _log2(rank + 2)  # +2 because rank is 0-indexed, denom starts at log2(2)
    return gain


def idcg_at_k(n_relevant: int, k: int) -> float:
    """Ideal DCG: n_relevant items placed at the top k positions."""
    n = min(n_relevant, k)
    return sum(1.0 / _log2(rank + 2) for rank in range(n))


def dcg_graded_at_k(
    ranked_k: Sequence[int], relevance: dict[int, float]
) -> float:
    """Graded DCG: gain = relevance[item] (0 for items not in dict)."""
    gain = 0.0
    for rank, item in enumerate(ranked_k):
        g = relevance.get(item, 0.0)
        if g > 0:
            gain += g / _log2(rank + 2)
    return gain


def idcg_graded_at_k(relevance: dict[int, float], k: int) -> float:
    """Ideal graded DCG: sort gains in descending order and place at top k."""
    top_gains = sorted(relevance.values(), reverse=True)[:k]
    return sum(g / _log2(rank + 2) for rank, g in enumerate(top_gains) if g > 0)


# ---------------------------------------------------------------------------
# Per-user metric functions
# ---------------------------------------------------------------------------

def ndcg_at_k(ranked_k: Sequence[int], relevant: set[int]) -> float:
    """Binary NDCG@k.  Returns 0.0 when there are no relevant items."""
    n_rel = len(relevant)
    if n_rel == 0:
        return 0.0
    ideal = idcg_at_k(n_rel, len(ranked_k))
    if ideal == 0.0:
        return 0.0
    return dcg_at_k(ranked_k, relevant) / ideal


def ndcg_graded_at_k(ranked_k: Sequence[int], relevance: dict[int, float]) -> float:
    """Graded NDCG@k.  relevance maps item_idx → gain (0 for not relevant).

    Gain convention (see configs/base.yaml):
        rating 4 → gain 1, rating 5 → gain 2.
    Returns 0.0 when total gain is 0.
    """
    if not relevance or all(g == 0 for g in relevance.values()):
        return 0.0
    ideal = idcg_graded_at_k(relevance, len(ranked_k))
    if ideal == 0.0:
        return 0.0
    return dcg_graded_at_k(ranked_k, relevance) / ideal


def recall_at_k(ranked_k: Sequence[int], relevant: set[int]) -> float:
    """Recall@k = |relevant ∩ top-k| / |relevant|.  Returns 0.0 when |relevant|=0."""
    if not relevant:
        return 0.0
    hits = sum(1 for item in ranked_k if item in relevant)
    return hits / len(relevant)


def hit_rate_at_k(ranked_k: Sequence[int], relevant: set[int]) -> float:
    """HitRate@k = 1 if any relevant item in top-k, else 0."""
    return float(any(item in relevant for item in ranked_k))


def average_precision_at_k(ranked_k: Sequence[int], relevant: set[int]) -> float:
    """Average Precision@k.

    AP@k = (1 / min(|R|, k)) * Σ P@i * rel(i)
    where P@i = precision at cut i, rel(i) = 1 if item at position i is relevant.
    Returns 0.0 when relevant is empty.
    """
    if not relevant:
        return 0.0
    k = len(ranked_k)
    denom = min(len(relevant), k)
    hits = 0
    running_sum = 0.0
    for i, item in enumerate(ranked_k):
        if item in relevant:
            hits += 1
            running_sum += hits / (i + 1)
    return running_sum / denom


# ---------------------------------------------------------------------------
# Population-level metrics (computed after collecting per-user top-k lists)
# ---------------------------------------------------------------------------

def catalogue_coverage_at_k(
    all_ranked_k: list[np.ndarray], n_items: int
) -> float:
    """Catalogue coverage@k = |union of all users' top-k recs| / n_items."""
    if n_items == 0:
        return 0.0
    seen: set[int] = set()
    for ranked in all_ranked_k:
        seen.update(ranked.tolist())
    return len(seen) / n_items


def avg_popularity_at_k(
    ranked_k: Sequence[int], pop_counts: np.ndarray | dict[int, int]
) -> float:
    """Average popularity of top-k recommended items (novelty proxy; lower = more novel).

    pop_counts: array indexed by item_idx, or dict mapping item_idx → count.
    """
    if len(ranked_k) == 0:
        return 0.0
    if isinstance(pop_counts, dict):
        vals = [float(pop_counts.get(item, 0)) for item in ranked_k]
    else:
        vals = [float(pop_counts[item]) for item in ranked_k]
    return float(np.mean(vals))


# ---------------------------------------------------------------------------
# Convenience: compute all metrics at once for a single user
# ---------------------------------------------------------------------------

def compute_metrics(
    ranked_k: np.ndarray,
    relevant: set[int],
    relevance_graded: dict[int, float] | None,
    pop_counts: np.ndarray | None = None,
) -> dict[str, float]:
    """Compute all metrics for one user at the given k.

    ranked_k: pre-ranked items (length = k, train excluded)
    relevant: set of item indices with rating >= threshold in held-out split
    relevance_graded: dict item_idx → graded gain (optional; for graded NDCG)
    pop_counts: array(n_items) of liked counts (optional; for avg_popularity)
    """
    result: dict[str, float] = {
        "ndcg": ndcg_at_k(ranked_k, relevant),
        "recall": recall_at_k(ranked_k, relevant),
        "hit_rate": hit_rate_at_k(ranked_k, relevant),
        "map": average_precision_at_k(ranked_k, relevant),
    }
    if relevance_graded is not None:
        result["ndcg_graded"] = ndcg_graded_at_k(ranked_k, relevance_graded)
    if pop_counts is not None:
        result["avg_pop"] = avg_popularity_at_k(ranked_k, pop_counts)
    return result
