"""Candidate union: merge candidates from multiple rankers, measure recall.

Each source (ALS, content, baseline…) contributes its top-K candidates.
The union recall is the fraction of relevant items covered across all sources.
Used to verify that combining sources improves overall candidate recall before
the LightGBM reranker (Phase 5) narrows the final list.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Recall helpers
# ---------------------------------------------------------------------------

def recall_at_k_candidates(
    candidates: np.ndarray,     # (k,) item indices
    relevant: set[int],
) -> float:
    """Fraction of relevant items in the candidate set."""
    if not relevant:
        return 0.0
    hits = sum(1 for c in candidates if c in relevant)
    return hits / len(relevant)


# ---------------------------------------------------------------------------
# CandidateUnion
# ---------------------------------------------------------------------------

class CandidateUnion:
    """Take top-K from each source, merge, return union of item indices.

    Usage::

        union = CandidateUnion({"als": als_ranker, "content": content_ranker})
        candidates = union.candidates_for_user(user_idx, exclude=train_items, k=200)

    At evaluation time, the union recall@K is computed over all warm users.
    """

    def __init__(self, rankers: dict[str, object]) -> None:
        """rankers: {name → Ranker} mapping.  Each must implement score_all(user_idx)."""
        self._rankers = rankers

    @property
    def source_names(self) -> list[str]:
        return list(self._rankers.keys())

    def candidates_for_user(
        self,
        user_idx: int,
        exclude: set[int] | None = None,
        k: int = 200,
    ) -> np.ndarray:
        """Return union of top-k candidates from every source (excluding train items).

        Returns array of unique item indices.
        """
        from matinee_ml.eval import rank_items

        exclude = exclude or set()
        seen: set[int] = set()
        result: list[int] = []

        for ranker in self._rankers.values():
            scores = ranker.score_all(user_idx)
            top_k = rank_items(scores, np.array(list(exclude), dtype=np.int32), k)
            for idx in top_k:
                if idx not in seen:
                    seen.add(idx)
                    result.append(int(idx))

        return np.array(result, dtype=np.int32)


# ---------------------------------------------------------------------------
# Evaluation helper
# ---------------------------------------------------------------------------

@dataclass
class CandidateRecallResult:
    """Recall@K results for each source and their union."""

    source_recalls: dict[str, dict[int, float]]   # source_name → {k → mean_recall}
    union_recalls: dict[int, float]                # {k → mean_recall}
    n_users: int

    def print_table(self) -> None:
        k_list = sorted(next(iter(self.source_recalls.values())).keys())
        sources = list(self.source_recalls.keys()) + ["union"]
        col_w = 10
        name_w = 16
        header = f"{'Source':<{name_w}}" + "".join(f"  {'recall@'+str(k):>{col_w}}" for k in k_list)
        print("\n── Candidate Recall Evaluation ──────────────────────")
        print(f"Users evaluated: {self.n_users:,}")
        print(header)
        print("-" * len(header))
        for src in sources:
            row = f"{src:<{name_w}}"
            recalls = self.source_recalls.get(src, self.union_recalls)
            for k in k_list:
                val = recalls.get(k, 0.0)
                row += f"  {val:>{col_w}.4f}"
            print(row)
        print("─" * len(header))


def evaluate_candidate_recall(
    rankers: dict[str, object],
    train_df: pd.DataFrame,
    target_df: pd.DataFrame,
    mapping,
    k_list: list[int] | None = None,
    liked_threshold: int = 4,
) -> CandidateRecallResult:
    """Measure recall@K for each source and their union over warm users.

    k = candidates per source.  The union is the set of all unique items across
    every source; its recall is measured on the whole set (not truncated to k),
    since the reranker sees the full union and picks the final top-N from it.
    """
    from matinee_ml.eval import rank_items

    if k_list is None:
        k_list = [50, 100, 200]

    # Build lookup structures
    train_items_per_user: dict[int, set[int]] = {}
    for uid, mid in zip(train_df["user_id"], train_df["movie_id"]):
        u_idx = mapping.user_id2idx.get(int(uid))
        m_idx = mapping.movie_id2idx.get(int(mid))
        if u_idx is not None and m_idx is not None:
            train_items_per_user.setdefault(u_idx, set()).add(m_idx)

    relevant_per_user: dict[int, set[int]] = {}
    for uid, mid, rating in zip(target_df["user_id"], target_df["movie_id"], target_df["rating"]):
        u_idx = mapping.user_id2idx.get(int(uid))
        m_idx = mapping.movie_id2idx.get(int(mid))
        if u_idx is None or m_idx is None:
            continue
        if rating >= liked_threshold:
            relevant_per_user.setdefault(u_idx, set()).add(m_idx)

    warm_user_indices = sorted(
        set(train_items_per_user.keys()) & set(relevant_per_user.keys())
    )

    # Per-source per-user recall arrays
    source_recalls_per_user: dict[str, dict[int, list[float]]] = {
        src: {k: [] for k in k_list} for src in rankers
    }
    union_recalls_per_user: dict[int, list[float]] = {k: [] for k in k_list}

    n_evaluated = 0

    for u_idx in warm_user_indices:
        rel = relevant_per_user.get(u_idx, set())
        if not rel:
            continue
        exclude = train_items_per_user.get(u_idx, set())
        exc_arr = np.array(list(exclude), dtype=np.int32)

        # Per-source top-k candidates and recall
        source_tops: dict[str, dict[int, np.ndarray]] = {}
        for src_name, ranker in rankers.items():
            scores = ranker.score_all(u_idx)
            source_tops[src_name] = {}
            for k in k_list:
                top = rank_items(scores, exc_arr, k)
                source_tops[src_name][k] = top
                r = recall_at_k_candidates(top, rel)
                source_recalls_per_user[src_name][k].append(r)

        # Union recall: measure on ALL unique items across all sources at this k
        for k in k_list:
            seen: set[int] = set()
            for src_name in rankers:
                for idx in source_tops[src_name][k]:
                    seen.add(int(idx))
            r = recall_at_k_candidates(np.array(list(seen), dtype=np.int32), rel)
            union_recalls_per_user[k].append(r)

        n_evaluated += 1

    # Aggregate
    source_means: dict[str, dict[int, float]] = {}
    for src in rankers:
        source_means[src] = {
            k: float(np.mean(source_recalls_per_user[src][k])) if source_recalls_per_user[src][k] else 0.0
            for k in k_list
        }
    union_means: dict[int, float] = {
        k: float(np.mean(union_recalls_per_user[k])) if union_recalls_per_user[k] else 0.0
        for k in k_list
    }

    logger.info(
        "Candidate recall evaluated over %d users | sources: %s",
        n_evaluated, list(rankers.keys()),
    )

    return CandidateRecallResult(
        source_recalls=source_means,
        union_recalls=union_means,
        n_users=n_evaluated,
    )
