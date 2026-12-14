"""Warm and cold-start splits.

Warm split: per-user chronological 80/10/10.
Cold split: 20% of users held out entirely (never seen during training).

See docs/decisions.md#D-02 (burst-rating caveat) and #D-03 (cold-hold-out).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix


def temporal_split(
    ratings: pd.DataFrame,
    val_frac: float = 0.10,
    test_frac: float = 0.10,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Per-user chronological split, ties broken by movie_id (see D-02).

    Returns (train, val, test) DataFrames.
    """
    # Sort by (user_id, timestamp, movie_id) — movie_id breaks timestamp ties
    # deterministically across runs (D-02).
    r = ratings.sort_values(["user_id", "timestamp", "movie_id"]).copy()
    r["_rank"] = r.groupby("user_id").cumcount()
    r["_total"] = r.groupby("user_id")["_rank"].transform("count")
    r["_pct"] = r["_rank"] / r["_total"]

    train_mask = r["_pct"] < 1 - val_frac - test_frac
    val_mask = (r["_pct"] >= 1 - val_frac - test_frac) & (r["_pct"] < 1 - test_frac)
    test_mask = r["_pct"] >= 1 - test_frac

    drop = ["_rank", "_total", "_pct"]
    return (
        r[train_mask].drop(columns=drop).reset_index(drop=True),
        r[val_mask].drop(columns=drop).reset_index(drop=True),
        r[test_mask].drop(columns=drop).reset_index(drop=True),
    )


def cold_split(
    users: pd.DataFrame,
    ratings: pd.DataFrame,
    cold_frac: float = 0.20,
    stratify_by: list[str] | None = None,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Hold out `cold_frac` of users entirely (stratified by demographic).

    Returns (warm_users, cold_users, warm_ratings, cold_ratings).
    Cold users are NEVER used in training, feature computation, or tuning.
    """
    if stratify_by is None:
        stratify_by = ["age_group", "gender"]

    rng = np.random.default_rng(seed)

    # Stratified sampling: for each stratum, hold out cold_frac
    cold_ids: list[int] = []
    strata = users.groupby(stratify_by, observed=False)
    for _, group in strata:
        uids = group["user_id"].to_numpy()
        n_cold = max(1, round(len(uids) * cold_frac))
        chosen = rng.choice(uids, size=n_cold, replace=False)
        cold_ids.extend(chosen.tolist())

    cold_id_set = set(cold_ids)
    warm_users = users[~users["user_id"].isin(cold_id_set)].reset_index(drop=True)
    cold_users = users[users["user_id"].isin(cold_id_set)].reset_index(drop=True)
    warm_ratings = ratings[~ratings["user_id"].isin(cold_id_set)].reset_index(drop=True)
    cold_ratings = ratings[ratings["user_id"].isin(cold_id_set)].reset_index(drop=True)

    return warm_users, cold_users, warm_ratings, cold_ratings


def build_csr(
    user_indices: np.ndarray,
    item_indices: np.ndarray,
    values: np.ndarray,
    n_users: int,
    n_items: int,
) -> csr_matrix:
    """Build a sparse user-item matrix in CSR format."""
    return csr_matrix(
        (values, (user_indices, item_indices)),
        shape=(n_users, n_items),
        dtype=np.float32,
    )


def build_liked_csr(
    user_indices: np.ndarray,
    item_indices: np.ndarray,
    ratings_values: np.ndarray,
    n_users: int,
    n_items: int,
    threshold: int = 4,
) -> csr_matrix:
    """Build a binary liked matrix (value=1 for rating >= threshold)."""
    mask = ratings_values >= threshold
    ones = np.ones(mask.sum(), dtype=np.float32)
    return build_csr(user_indices[mask], item_indices[mask], ones, n_users, n_items)
