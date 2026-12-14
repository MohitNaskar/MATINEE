"""Feature extraction for the LightGBM reranker (Phase 5).

Feature groups:
  - Item:      log_pop, avg_rating, n_genres
  - User:      n_liked, mean_rating, age_num, gender_m
  - User-item: als_score, als_score_norm, als_rank_norm,
               content_score, content_score_norm, content_rank_norm,
               in_als_top50, in_content_top50

All features are computed from warm_train data only (no val/test leakage).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FEATURE_COLS = [
    "als_score",
    "als_score_norm",
    "als_rank_norm",
    "content_score",
    "content_score_norm",
    "content_rank_norm",
    "in_als_top50",
    "in_content_top50",
    "log_pop",
    "avg_rating",
    "n_genres",
    "user_n_liked",
    "user_mean_rating",
    "user_age_num",
    "user_gender_m",
]

AGE_BUCKET_ORDER = {
    "under_18": 0, "18-24": 1, "25-34": 2, "35-44": 3,
    "45-49": 4, "50-55": 5, "56+": 6,
}


# ---------------------------------------------------------------------------
# Pre-computed feature arrays (one entry per item or per user)
# ---------------------------------------------------------------------------

@dataclass
class ItemFeatures:
    log_pop: np.ndarray      # (n_items,) log(1 + liked_count)
    avg_rating: np.ndarray   # (n_items,) mean rating in warm_train
    n_genres: np.ndarray     # (n_items,) number of genres


@dataclass
class UserFeatures:
    n_liked: np.ndarray      # (n_users,) count of liked items in warm_train
    mean_rating: np.ndarray  # (n_users,) mean rating in warm_train
    age_num: np.ndarray      # (n_users,) ordinal age bucket (0–6)
    gender_m: np.ndarray     # (n_users,) 1=M, 0=F


def build_item_features(
    train_df: pd.DataFrame,
    movies: pd.DataFrame,
    mapping,
    pop_counts: pd.Series,
    liked_threshold: int = 4,
) -> ItemFeatures:
    n_items = mapping.n_items

    # popularity
    log_pop = np.zeros(n_items, dtype=np.float32)
    for mid, cnt in pop_counts.items():
        idx = mapping.movie_id2idx.get(int(mid))
        if idx is not None:
            log_pop[idx] = float(np.log1p(cnt))

    # average rating in train
    avg_rating = np.zeros(n_items, dtype=np.float32)
    count_rating = np.zeros(n_items, dtype=np.int32)
    for mid, r in zip(train_df["movie_id"], train_df["rating"]):
        idx = mapping.movie_id2idx.get(int(mid))
        if idx is not None:
            avg_rating[idx] += float(r)
            count_rating[idx] += 1
    mask = count_rating > 0
    avg_rating[mask] /= count_rating[mask]

    # number of genres
    n_genres = np.zeros(n_items, dtype=np.float32)
    for _, row in movies.iterrows():
        idx = mapping.movie_id2idx.get(int(row["movie_id"]))
        if idx is None:
            continue
        g = row.get("genres", [])
        n_genres[idx] = float(len(g) if isinstance(g, list) else len(str(g).split("|")))

    return ItemFeatures(log_pop=log_pop, avg_rating=avg_rating, n_genres=n_genres)


def build_user_features(
    train_df: pd.DataFrame,
    users: pd.DataFrame,
    mapping,
    liked_threshold: int = 4,
) -> UserFeatures:
    n_users = mapping.n_users

    n_liked = np.zeros(n_users, dtype=np.float32)
    mean_rating = np.zeros(n_users, dtype=np.float32)
    count_rat = np.zeros(n_users, dtype=np.int32)

    for uid, r in zip(train_df["user_id"], train_df["rating"]):
        u_idx = mapping.user_id2idx.get(int(uid))
        if u_idx is None:
            continue
        mean_rating[u_idx] += float(r)
        count_rat[u_idx] += 1
        if r >= liked_threshold:
            n_liked[u_idx] += 1.0

    mask = count_rat > 0
    mean_rating[mask] /= count_rat[mask]

    age_num = np.zeros(n_users, dtype=np.float32)
    gender_m = np.zeros(n_users, dtype=np.float32)
    for _, row in users.iterrows():
        u_idx = mapping.user_id2idx.get(int(row["user_id"]))
        if u_idx is None:
            continue
        age_num[u_idx] = float(AGE_BUCKET_ORDER.get(str(row.get("age_group", "")), 2))
        gender_m[u_idx] = 1.0 if str(row.get("gender", "M")) == "M" else 0.0

    return UserFeatures(
        n_liked=n_liked, mean_rating=mean_rating, age_num=age_num, gender_m=gender_m
    )


# ---------------------------------------------------------------------------
# Per-candidate feature builder (vectorised, called once per user)
# ---------------------------------------------------------------------------

def build_candidate_feature_matrix(
    item_indices: np.ndarray,       # (n_cands,) item indices
    als_scores: np.ndarray,         # (n_cands,) raw ALS scores for these items
    content_scores: np.ndarray,     # (n_cands,) raw content scores for these items
    als_top50_set: set[int],        # set of item indices in ALS top-50
    content_top50_set: set[int],    # set of item indices in content top-50
    item_feats: ItemFeatures,
    user_feats: UserFeatures,
    user_idx: int,
) -> np.ndarray:
    """Return float32 matrix of shape (n_cands, len(FEATURE_COLS))."""
    n = len(item_indices)

    def _norm(arr: np.ndarray) -> np.ndarray:
        lo, hi = arr.min(), arr.max()
        if hi == lo:
            return np.zeros_like(arr)
        return (arr - lo) / (hi - lo)

    def _rank_norm(arr: np.ndarray) -> np.ndarray:
        # 1.0 for top-scored item → 0.0 for bottom
        order = np.argsort(arr)[::-1]
        ranks = np.empty(n, dtype=np.float32)
        ranks[order] = np.linspace(1.0, 0.0, n)
        return ranks

    als_norm = _norm(als_scores)
    als_rank = _rank_norm(als_scores)
    con_norm = _norm(content_scores)
    con_rank = _rank_norm(content_scores)

    in_als50 = np.array([1.0 if int(i) in als_top50_set else 0.0 for i in item_indices], dtype=np.float32)
    in_con50 = np.array([1.0 if int(i) in content_top50_set else 0.0 for i in item_indices], dtype=np.float32)

    lp = item_feats.log_pop[item_indices]
    ar = item_feats.avg_rating[item_indices]
    ng = item_feats.n_genres[item_indices]

    u_nl  = np.full(n, user_feats.n_liked[user_idx],    dtype=np.float32)
    u_mr  = np.full(n, user_feats.mean_rating[user_idx], dtype=np.float32)
    u_age = np.full(n, user_feats.age_num[user_idx],     dtype=np.float32)
    u_gen = np.full(n, user_feats.gender_m[user_idx],    dtype=np.float32)

    return np.column_stack([
        als_scores, als_norm, als_rank,
        content_scores, con_norm, con_rank,
        in_als50, in_con50,
        lp, ar, ng,
        u_nl, u_mr, u_age, u_gen,
    ]).astype(np.float32)
