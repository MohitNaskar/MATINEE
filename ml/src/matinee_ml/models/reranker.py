"""LightGBM LambdaRank reranker (Phase 5).

Training:
  - Candidates: union of ALS top-K + content top-K per user
  - Labels:     0 / 1 / 2  (not seen / liked / highly liked in target split)
  - Objective:  lambdarank (NDCG optimisation)

Serving (Ranker Protocol):
  - score_all(user_idx) → (n_items,) scores
  - Non-candidate items get score -np.inf so the eval harness ranks them last.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from matinee_ml.features import (
    FEATURE_COLS,
    build_candidate_feature_matrix,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Candidate + feature + label builder
# ---------------------------------------------------------------------------

def _build_training_data(
    als_ranker,
    content_ranker,
    train_df: pd.DataFrame,
    target_df: pd.DataFrame,
    mapping,
    item_feats,
    user_feats,
    candidate_k: int = 200,
    liked_threshold: int = 4,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """Build (X, y, groups) for LightGBM LambdaRank.

    Returns:
        X      : float32 (total_cands, n_features)
        y      : int32   (total_cands,)   labels 0/1/2
        groups : list[int] — number of candidates per user (query group sizes)
    """
    from matinee_ml.eval import rank_items

    # Build lookups from target_df
    target_liked: dict[int, dict[int, int]] = {}   # u_idx → {m_idx → grade}
    for uid, mid, rating in zip(target_df["user_id"], target_df["movie_id"], target_df["rating"]):
        u_idx = mapping.user_id2idx.get(int(uid))
        m_idx = mapping.movie_id2idx.get(int(mid))
        if u_idx is None or m_idx is None:
            continue
        if rating >= liked_threshold:
            grade = 2 if rating >= 5 else 1
            target_liked.setdefault(u_idx, {})[m_idx] = grade

    # Build train exclusions per user
    train_excl: dict[int, set[int]] = {}
    for uid, mid in zip(train_df["user_id"], train_df["movie_id"]):
        u_idx = mapping.user_id2idx.get(int(uid))
        m_idx = mapping.movie_id2idx.get(int(mid))
        if u_idx is not None and m_idx is not None:
            train_excl.setdefault(u_idx, set()).add(m_idx)

    warm_users = sorted(
        set(train_excl.keys()) & set(target_liked.keys())
    )

    all_X: list[np.ndarray] = []
    all_y: list[np.ndarray] = []
    groups: list[int] = []

    for u_idx in warm_users:
        excl = train_excl.get(u_idx, set())
        exc_arr = np.array(list(excl), dtype=np.int32)

        als_scores_full = als_ranker.score_all(u_idx)
        con_scores_full = content_ranker.score_all(u_idx)

        als_top = rank_items(als_scores_full, exc_arr, candidate_k)
        con_top = rank_items(con_scores_full, exc_arr, candidate_k)
        als_top50 = set(als_top[:50].tolist())
        con_top50 = set(con_top[:50].tolist())

        # Union (preserve ALS order first)
        seen: set[int] = set()
        candidates: list[int] = []
        for idx in np.concatenate([als_top, con_top]):
            i = int(idx)
            if i not in seen:
                seen.add(i)
                candidates.append(i)

        cand_arr = np.array(candidates, dtype=np.int32)
        als_cand_scores = als_scores_full[cand_arr]
        con_cand_scores = con_scores_full[cand_arr]

        X_u = build_candidate_feature_matrix(
            cand_arr, als_cand_scores, con_cand_scores,
            als_top50, con_top50, item_feats, user_feats, u_idx,
        )

        rel = target_liked.get(u_idx, {})
        y_u = np.array([rel.get(int(i), 0) for i in cand_arr], dtype=np.int32)

        all_X.append(X_u)
        all_y.append(y_u)
        groups.append(len(cand_arr))

    if not all_X:
        raise ValueError("No training candidates generated — check that target_df has overlapping users.")

    X = np.vstack(all_X)
    y = np.concatenate(all_y)
    return X, y, groups


# ---------------------------------------------------------------------------
# LGBMReranker
# ---------------------------------------------------------------------------

class LGBMReranker:
    """LightGBM LambdaRank reranker implementing the Ranker Protocol.

    At score_all time, generates union candidates from ALS + content, extracts
    features, and runs the trained model. Non-candidate items get -np.inf.
    """

    def __init__(
        self,
        lgb_model,
        als_ranker,
        content_ranker,
        item_feats,
        user_feats,
        candidate_k: int = 200,
        n_items: int = 0,
    ) -> None:
        self._model = lgb_model
        self._als = als_ranker
        self._content = content_ranker
        self._item_feats = item_feats
        self._user_feats = user_feats
        self._candidate_k = candidate_k
        self._n_items = n_items

    @classmethod
    def fit(
        cls,
        als_ranker,
        content_ranker,
        train_df: pd.DataFrame,
        target_df: pd.DataFrame,
        mapping,
        item_feats,
        user_feats,
        candidate_k: int = 200,
        liked_threshold: int = 4,
        seed: int = 42,
        num_leaves: int = 63,
        n_estimators: int = 300,
        learning_rate: float = 0.05,
        min_child_samples: int = 20,
        label_gain: list[float] | None = None,
        verbose: int = -1,
    ) -> "LGBMReranker":
        import lightgbm as lgb

        logger.info("Building training data for LGBMReranker (k=%d per source)…", candidate_k)
        X, y, groups = _build_training_data(
            als_ranker, content_ranker, train_df, target_df, mapping,
            item_feats, user_feats, candidate_k, liked_threshold, seed,
        )
        logger.info(
            "Training data: %d rows, %d users, %d features | positives=%.1f%%",
            len(y), len(groups), X.shape[1], 100 * (y > 0).mean(),
        )

        label_gain = label_gain or [0, 1, 3]
        model = lgb.LGBMRanker(
            objective="lambdarank",
            boosting_type="gbdt",
            num_leaves=num_leaves,
            n_estimators=n_estimators,
            learning_rate=learning_rate,
            min_child_samples=min_child_samples,
            label_gain=label_gain,
            random_state=seed,
            verbose=verbose,
        )
        model.fit(
            pd.DataFrame(X, columns=FEATURE_COLS), y,
            group=groups,
        )
        logger.info("LGBMReranker trained.")

        return cls(
            lgb_model=model,
            als_ranker=als_ranker,
            content_ranker=content_ranker,
            item_feats=item_feats,
            user_feats=user_feats,
            candidate_k=candidate_k,
            n_items=mapping.n_items,
        )

    def score_all(self, user_idx: int) -> np.ndarray:
        from matinee_ml.eval import rank_items

        als_scores_full = self._als.score_all(user_idx)
        con_scores_full = self._content.score_all(user_idx)

        als_top = rank_items(als_scores_full, np.empty(0, dtype=np.int32), self._candidate_k)
        con_top = rank_items(con_scores_full, np.empty(0, dtype=np.int32), self._candidate_k)
        als_top50 = set(als_top[:50].tolist())
        con_top50 = set(con_top[:50].tolist())

        seen: set[int] = set()
        candidates: list[int] = []
        for idx in np.concatenate([als_top, con_top]):
            i = int(idx)
            if i not in seen:
                seen.add(i)
                candidates.append(i)

        cand_arr = np.array(candidates, dtype=np.int32)
        X = build_candidate_feature_matrix(
            cand_arr,
            als_scores_full[cand_arr],
            con_scores_full[cand_arr],
            als_top50, con_top50,
            self._item_feats, self._user_feats, user_idx,
        )
        lgb_scores = self._model.predict(X)

        out = np.full(self._n_items, -np.inf, dtype=np.float64)
        out[cand_arr] = lgb_scores
        return out

    def save(self, path) -> None:
        import pickle
        from pathlib import Path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self, f)

    @classmethod
    def load(cls, path) -> "LGBMReranker":
        import pickle
        with open(path, "rb") as f:
            return pickle.load(f)

    def feature_importance(self) -> pd.DataFrame:
        return pd.DataFrame({
            "feature": FEATURE_COLS,
            "importance": self._model.feature_importances_,
        }).sort_values("importance", ascending=False).reset_index(drop=True)
