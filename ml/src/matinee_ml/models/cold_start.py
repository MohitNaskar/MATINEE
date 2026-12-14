"""ALS fold-in cold-start: recommend for users not seen during training.

ALS fold-in (D-05 / per architecture decisions):
  Given the trained item factors Y and a new user's seed interactions,
  compute user factors analytically without retraining:

    A = Y^T Y + Σ_{i∈seeds} (c_i - 1) y_i y_i^T + λ I
    b = Σ_{i∈seeds} c_i y_i
    x_u = A^{-1} b

  where c_i = 1 + alpha * rating_i is the confidence for seed item i.

Fallback strategy (by seed count):
  0 seeds → demographic popularity (age_group × gender cell)
  1+ seeds → ALS fold-in
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Fold-in computation
# ---------------------------------------------------------------------------

def als_fold_in(
    item_factors: np.ndarray,           # (n_items, d)
    interaction_indices: np.ndarray,    # (k,) item indices in seed set
    interaction_values: np.ndarray,     # (k,) rating values (1–5 or 0/1)
    YTY: np.ndarray | None = None,      # (d, d) pre-computed Y^T Y
    alpha: float = 40.0,
    regularization: float = 0.01,
) -> np.ndarray:
    """Return fold-in user factors of shape (d,).

    If no interactions are provided, returns a zero vector.
    YTY is pre-computable once and passed in to avoid re-computation per user.
    """
    d = item_factors.shape[1]

    if len(interaction_indices) == 0:
        return np.zeros(d, dtype=np.float32)

    if YTY is None:
        YTY = item_factors.T @ item_factors  # (d, d)

    Yi = item_factors[interaction_indices].astype(np.float64)   # (k, d)
    vals = interaction_values.astype(np.float64)                 # (k,)

    # extra confidence beyond the baseline c=1 for each rated item
    extra_conf = alpha * vals    # (k,)

    # A = Y^T Y + Σ (c_i - 1) y_i y_i^T + reg I
    A = YTY.astype(np.float64) + regularization * np.eye(d, dtype=np.float64)
    A += (Yi * extra_conf[:, None]).T @ Yi   # rank-k update

    # b = Σ c_i y_i  (preference = 1 for all seed items)
    b = Yi.T @ (1.0 + extra_conf)   # (d,)

    u = np.linalg.solve(A, b)
    return u.astype(np.float32)


# ---------------------------------------------------------------------------
# ColdStartRanker
# ---------------------------------------------------------------------------

class ColdStartRanker:
    """Recommend for cold users via ALS fold-in + demographic popularity fallback.

    Usage::

        ranker = ColdStartRanker.from_als(als_ranker, demo_pop_ranker, mapping, cfg)
        scores = ranker.score_for_user(seed_ratings_df, age_group="25-34", gender="M")
    """

    def __init__(
        self,
        item_factors: np.ndarray,   # (n_items, d)
        YTY: np.ndarray,            # (d, d) cached Y^T Y
        demo_pop_ranker,            # DemographicPopRanker (fallback)
        mapping,
        alpha: float = 40.0,
        regularization: float = 0.01,
        min_seeds_for_foldin: int = 1,
    ) -> None:
        self._if = item_factors
        self._YTY = YTY
        self._demo = demo_pop_ranker
        self._mapping = mapping
        self._alpha = alpha
        self._reg = regularization
        self._min_seeds = min_seeds_for_foldin

    @classmethod
    def from_als(
        cls,
        als_ranker,
        demo_pop_ranker,
        mapping,
        alpha: float = 40.0,
        regularization: float = 0.01,
        min_seeds_for_foldin: int = 1,
    ) -> "ColdStartRanker":
        IF = als_ranker._if.astype(np.float64)
        YTY = (IF.T @ IF).astype(np.float64)
        return cls(
            item_factors=als_ranker._if,
            YTY=YTY,
            demo_pop_ranker=demo_pop_ranker,
            mapping=mapping,
            alpha=alpha,
            regularization=regularization,
            min_seeds_for_foldin=min_seeds_for_foldin,
        )

    def score_for_user(
        self,
        seed_ratings: pd.DataFrame,     # cols: movie_id, rating (may be empty)
        age_group: str = "",
        gender: str = "M",
        exclude_movie_ids: set[int] | None = None,
    ) -> np.ndarray:
        """Return (n_items,) scores.

        Empty seed → demographic popularity.
        1+ seeds  → ALS fold-in score = item_factors @ user_factors.
        """
        n_items = self._mapping.n_items

        # Map seed movie_ids to indices
        seed_indices: list[int] = []
        seed_values: list[float] = []
        if not seed_ratings.empty:
            for _, row in seed_ratings.iterrows():
                m_idx = self._mapping.movie_id2idx.get(int(row["movie_id"]))
                if m_idx is not None:
                    seed_indices.append(m_idx)
                    seed_values.append(float(row["rating"]))

        if len(seed_indices) < self._min_seeds:
            scores = self._demo_scores(age_group, gender)
        else:
            u = als_fold_in(
                self._if,
                np.array(seed_indices, dtype=np.int32),
                np.array(seed_values, dtype=np.float32),
                YTY=self._YTY,
                alpha=self._alpha,
                regularization=self._reg,
            )
            scores = (self._if @ u).astype(np.float64)

        # Mask excluded items
        if exclude_movie_ids:
            for mid in exclude_movie_ids:
                m_idx = self._mapping.movie_id2idx.get(int(mid))
                if m_idx is not None:
                    scores[m_idx] = -np.inf

        return scores

    def _demo_scores(self, age_group: str, gender: str) -> np.ndarray:
        """Return demographic popularity scores for the given (age_group, gender) cell."""
        cell = (age_group, gender)
        # DemographicPopRanker stores _demo: dict[(age_group,gender) → score_array]
        demo_dict = getattr(self._demo, "_demo", {})
        if cell in demo_dict:
            return demo_dict[cell].astype(np.float64)
        global_arr = getattr(self._demo, "_global", None)
        if global_arr is not None:
            return global_arr.astype(np.float64)
        return np.zeros(self._mapping.n_items, dtype=np.float64)


# ---------------------------------------------------------------------------
# Cold-start evaluation helper
# ---------------------------------------------------------------------------

@dataclass
class ColdStartResult:
    """Recall and NDCG at different seed sizes, averaged over cold users."""
    seed_sizes: list[int]
    ndcg_at_10: dict[int, float]      # seed_size → mean NDCG@10
    recall_at_10: dict[int, float]    # seed_size → mean Recall@10
    hit_rate_at_10: dict[int, float]
    n_users: int

    def print_table(self) -> None:
        print("\n── Cold-Start Evaluation ─────────────────────────────")
        print(f"Cold users: {self.n_users}")
        header = f"{'Seeds':<8}  {'NDCG@10':>10}  {'Recall@10':>10}  {'HitRate@10':>10}"
        print(header)
        print("-" * len(header))
        for s in self.seed_sizes:
            print(
                f"{s:<8}  {self.ndcg_at_10[s]:>10.4f}  "
                f"{self.recall_at_10[s]:>10.4f}  "
                f"{self.hit_rate_at_10[s]:>10.4f}"
            )
        print("─" * len(header))


def evaluate_cold_start(
    cold_start_ranker: ColdStartRanker,
    cold_ratings: pd.DataFrame,
    cold_users: pd.DataFrame,
    mapping,
    seed_sizes: list[int] | None = None,
    liked_threshold: int = 4,
) -> ColdStartResult:
    """Evaluate cold-start at multiple seed sizes.

    For each cold user and each seed_size n:
      - Seed set: first n ratings (chronological order, by timestamp)
      - Held-out: remaining liked items
      - Score items, rank, compute NDCG@10 / Recall@10 / HitRate@10
    """
    from matinee_ml.eval import rank_items
    from matinee_ml.metrics import ndcg_at_k, recall_at_k, hit_rate_at_k

    if seed_sizes is None:
        seed_sizes = [0, 1, 3, 5, 10, 20]

    # Group ratings by user
    user_meta = cold_users.set_index("user_id")[["age_group", "gender"]].to_dict("index")
    user_ratings = cold_ratings.sort_values("timestamp").groupby("user_id")

    ndcg_vals: dict[int, list[float]] = {s: [] for s in seed_sizes}
    recall_vals: dict[int, list[float]] = {s: [] for s in seed_sizes}
    hit_vals: dict[int, list[float]] = {s: [] for s in seed_sizes}
    n_users = 0

    for uid, group in user_ratings:
        meta = user_meta.get(int(uid), {})
        age_group = str(meta.get("age_group", ""))
        gender = str(meta.get("gender", "M"))
        ratings_sorted = group.reset_index(drop=True)

        # Need at least liked items beyond any seed
        liked_mask = ratings_sorted["rating"] >= liked_threshold
        if liked_mask.sum() == 0:
            continue
        n_users += 1

        for n_seed in seed_sizes:
            seed_df = ratings_sorted.iloc[:n_seed] if n_seed > 0 else pd.DataFrame()
            seed_movie_ids = set(seed_df["movie_id"].tolist()) if not seed_df.empty else set()

            # Held-out: all liked items NOT in seed
            held_out_rows = ratings_sorted[
                liked_mask & ~ratings_sorted["movie_id"].isin(seed_movie_ids)
            ]
            if held_out_rows.empty:
                ndcg_vals[n_seed].append(0.0)
                recall_vals[n_seed].append(0.0)
                hit_vals[n_seed].append(0.0)
                continue

            relevant_indices = set(
                mapping.movie_id2idx[int(mid)]
                for mid in held_out_rows["movie_id"]
                if int(mid) in mapping.movie_id2idx
            )
            if not relevant_indices:
                continue

            seed_item_indices: set[int] = {
                mapping.movie_id2idx[int(mid)]
                for mid in seed_movie_ids
                if int(mid) in mapping.movie_id2idx
            }

            scores = cold_start_ranker.score_for_user(
                seed_df[["movie_id", "rating"]] if not seed_df.empty else seed_df,
                age_group=age_group,
                gender=gender,
                exclude_movie_ids=seed_movie_ids,
            )

            exc_arr = (np.array(list(seed_item_indices), dtype=np.int32)
                       if seed_item_indices else np.empty(0, dtype=np.int32))
            ranked10 = rank_items(scores, exc_arr, 10)

            ndcg_vals[n_seed].append(ndcg_at_k(ranked10, relevant_indices))
            recall_vals[n_seed].append(recall_at_k(ranked10, relevant_indices))
            hit_vals[n_seed].append(hit_rate_at_k(ranked10, relevant_indices))

    return ColdStartResult(
        seed_sizes=seed_sizes,
        ndcg_at_10={s: float(np.mean(v)) if v else 0.0 for s, v in ndcg_vals.items()},
        recall_at_10={s: float(np.mean(v)) if v else 0.0 for s, v in recall_vals.items()},
        hit_rate_at_10={s: float(np.mean(v)) if v else 0.0 for s, v in hit_vals.items()},
        n_users=n_users,
    )
