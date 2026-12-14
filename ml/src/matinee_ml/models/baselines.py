"""Baseline rankers for the Matinée recommendation pipeline.

All implement the Ranker Protocol: score_all(user_idx) → np.ndarray(n_items,).
Higher score = higher rank.  Train-item exclusion is handled by the eval harness.

Baselines:
  1. RandomRanker          — per-user random scores
  2. PopularityRanker      — global liked-count scores (same for all users)
  3. DemographicPopRanker  — per-(age_group, gender) liked counts; falls back to global
  4. GenreMatchRanker      — cosine similarity between user's liked-film genre profile
                             and each candidate film's genre vector
  5. ItemItemCFRanker      — item-item cosine or adjusted-cosine (Pearson) CF
"""
from __future__ import annotations

import logging
from typing import Literal

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Random
# ---------------------------------------------------------------------------

class RandomRanker:
    """Per-user random scores.  Seed is mixed with user_idx for variety."""

    def __init__(self, n_items: int, seed: int = 42) -> None:
        self.n_items = n_items
        self._seed = seed

    def score_all(self, user_idx: int) -> np.ndarray:
        rng = np.random.default_rng(self._seed + user_idx)
        return rng.random(self.n_items).astype(np.float32)


# ---------------------------------------------------------------------------
# 2. Global popularity
# ---------------------------------------------------------------------------

class PopularityRanker:
    """Scores items by their global liked-count in warm-train (same for all users)."""

    def __init__(self, pop_counts: pd.Series | np.ndarray, n_items: int | None = None) -> None:
        if isinstance(pop_counts, pd.Series):
            if n_items is None:
                n_items = len(pop_counts)
            arr = np.zeros(n_items, dtype=np.float32)
            for mid, cnt in pop_counts.items():
                idx = int(mid)
                if 0 <= idx < n_items:
                    arr[idx] = float(cnt)
            self._scores = arr
        else:
            self._scores = np.asarray(pop_counts, dtype=np.float32)

    @classmethod
    def from_data(
        cls,
        pop_counts: pd.Series,
        mapping,  # IdMapping
    ) -> "PopularityRanker":
        """Build from a {movie_id → count} Series and an IdMapping."""
        arr = np.zeros(mapping.n_items, dtype=np.float32)
        for movie_id, cnt in pop_counts.items():
            m_idx = mapping.movie_id2idx.get(int(movie_id))
            if m_idx is not None:
                arr[m_idx] = float(cnt)
        inst = cls.__new__(cls)
        inst._scores = arr
        return inst

    def score_all(self, user_idx: int) -> np.ndarray:  # noqa: ARG002
        return self._scores


# ---------------------------------------------------------------------------
# 3. Demographic popularity
# ---------------------------------------------------------------------------

class DemographicPopRanker:
    """Per-(age_group, gender) liked counts; falls back to global for small groups."""

    def __init__(
        self,
        global_scores: np.ndarray,
        demo_scores: dict[tuple[str, str], np.ndarray],
        user_demo: dict[int, tuple[str, str]],  # user_idx → (age_group, gender)
    ) -> None:
        self._global = global_scores
        self._demo = demo_scores
        self._user_demo = user_demo

    @classmethod
    def from_data(
        cls,
        pop_counts: pd.Series,
        demo_pop: dict[tuple[str, str], pd.Series],
        warm_users: pd.DataFrame,
        mapping,  # IdMapping
        min_group_size: int = 10,
    ) -> "DemographicPopRanker":
        n = mapping.n_items

        # Global scores
        global_arr = np.zeros(n, dtype=np.float32)
        for movie_id, cnt in pop_counts.items():
            m_idx = mapping.movie_id2idx.get(int(movie_id))
            if m_idx is not None:
                global_arr[m_idx] = float(cnt)

        # Demo scores: convert movie_id index → item_idx index
        demo_arrs: dict[tuple[str, str], np.ndarray] = {}
        for key, series in demo_pop.items():
            if series.sum() < min_group_size:
                continue
            arr = np.zeros(n, dtype=np.float32)
            for movie_id, cnt in series.items():
                m_idx = mapping.movie_id2idx.get(int(movie_id))
                if m_idx is not None:
                    arr[m_idx] = float(cnt)
            demo_arrs[key] = arr

        # User_idx → (age_group, gender)
        user_demo: dict[int, tuple[str, str]] = {}
        for _, row in warm_users.iterrows():
            u_idx = mapping.user_id2idx.get(int(row["user_id"]))
            if u_idx is not None:
                user_demo[u_idx] = (str(row["age_group"]), str(row["gender"]))

        return cls(global_arr, demo_arrs, user_demo)

    def score_all(self, user_idx: int) -> np.ndarray:
        demo_key = self._user_demo.get(user_idx)
        if demo_key is not None and demo_key in self._demo:
            return self._demo[demo_key]
        return self._global


# ---------------------------------------------------------------------------
# 4. Genre match
# ---------------------------------------------------------------------------

class GenreMatchRanker:
    """Cosine similarity between user's liked-film genre profile and each film's genre vector.

    User genre profile = mean of genre vectors of their liked train films.
    Film genre vector = binary (1 for each genre present).

    Serving: computed from stated genres and favourite films.
    """

    def __init__(
        self,
        item_genre_matrix: np.ndarray,  # (n_items, n_genres) float32
        user_profiles: np.ndarray,       # (n_users, n_genres) float32, unit-normalised
    ) -> None:
        # Pre-normalise item vectors once
        norms = np.linalg.norm(item_genre_matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self._item_norm = item_genre_matrix / norms          # (n_items, n_genres)
        self._user_profiles = user_profiles                  # already unit-normalised

    @classmethod
    def from_data(
        cls,
        train_df: pd.DataFrame,
        movies: pd.DataFrame,
        mapping,  # IdMapping
        liked_threshold: int = 4,
    ) -> "GenreMatchRanker":
        # Build genre vocabulary (sorted for reproducibility)
        all_genres: set[str] = set()
        for genres in movies["genres"]:
            all_genres.update(genres or [])
        genre_vocab = sorted(all_genres)
        g2i = {g: i for i, g in enumerate(genre_vocab)}
        n_genres = len(genre_vocab)
        n_items = mapping.n_items
        n_users = mapping.n_users

        # Item genre matrix (binary)
        item_genre = np.zeros((n_items, n_genres), dtype=np.float32)
        for _, row in movies.iterrows():
            m_idx = mapping.movie_id2idx.get(int(row["movie_id"]))
            if m_idx is None:
                continue
            for g in row.get("genres") or []:
                g_idx = g2i.get(g)
                if g_idx is not None:
                    item_genre[m_idx, g_idx] = 1.0

        # User genre profiles from liked train items
        liked = train_df[train_df["rating"] >= liked_threshold]
        user_profiles = np.zeros((n_users, n_genres), dtype=np.float32)
        for uid, mid in zip(liked["user_id"], liked["movie_id"]):
            u_idx = mapping.user_id2idx.get(int(uid))
            m_idx = mapping.movie_id2idx.get(int(mid))
            if u_idx is not None and m_idx is not None:
                user_profiles[u_idx] += item_genre[m_idx]

        # Normalise user profiles to unit norm
        norms = np.linalg.norm(user_profiles, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        user_profiles /= norms

        return cls(item_genre, user_profiles)

    def score_all(self, user_idx: int) -> np.ndarray:
        # scores = item_norm @ user_profile  (cosine similarity)
        return (self._item_norm @ self._user_profiles[user_idx]).astype(np.float32)


# ---------------------------------------------------------------------------
# 5. Item-item CF (cosine / adjusted-cosine / Pearson)
# ---------------------------------------------------------------------------

class ItemItemCFRanker:
    """Item-item collaborative filtering.

    similarity="cosine"  — standard cosine between item rating vectors.
    similarity="pearson" — adjusted cosine: subtract per-user mean before cosine,
                           which is equivalent to Pearson correlation between items.

    score_all(user_idx) = item_sim @ liked_indicator(user_idx)
    where liked_indicator[i] = 1 if user liked item i in train, else 0.
    """

    def __init__(
        self,
        item_sim: np.ndarray,          # (n_items, n_items) float32, symmetric
        liked_csr: csr_matrix,         # (n_users, n_items) binary liked matrix
    ) -> None:
        self._item_sim = item_sim      # dense; ~60MB for 3883 items
        self._liked = liked_csr

    @classmethod
    def from_data(
        cls,
        train_csr: csr_matrix,
        liked_csr: csr_matrix,
        similarity: Literal["cosine", "pearson"] = "cosine",
    ) -> "ItemItemCFRanker":
        """Compute item-item similarity and build the ranker.

        train_csr: (n_users, n_items) with actual ratings.
        liked_csr: (n_users, n_items) binary liked matrix.
        """
        logger.info("Computing item-item %s similarity …", similarity)

        # Item matrix: (n_items, n_users) sparse
        item_mat = train_csr.T.astype(np.float32)  # CSC or CSR depending on conversion

        if similarity == "pearson":
            # Adjusted-cosine: subtract per-user mean from every non-zero entry.
            # Work on the transposed CSR (now item rows, user columns).
            # We need user means from the full train_csr.
            user_sums = np.asarray(train_csr.sum(axis=1)).ravel()
            user_counts = np.diff(train_csr.indptr)  # number of rated items per user
            user_counts[user_counts == 0] = 1  # avoid division by zero
            user_means = user_sums / user_counts  # (n_users,)

            # Subtract user mean from every non-zero entry in train_csr
            coo = train_csr.tocoo().astype(np.float32)
            coo.data -= user_means[coo.row]
            item_mat = coo.T.tocsr()

        # L2-normalise each item (row of item_mat)
        from sklearn.preprocessing import normalize
        item_mat_norm = normalize(item_mat, norm="l2", axis=1)

        # Dense item-item similarity matrix (n_items × n_items)
        # For 3883 items this is ~60MB; fine on a laptop.
        item_sim = (item_mat_norm @ item_mat_norm.T).toarray().astype(np.float32)

        logger.info("Item-item similarity matrix: %s", item_sim.shape)
        return cls(item_sim, liked_csr)

    def score_all(self, user_idx: int) -> np.ndarray:
        # Liked indicator for this user (dense)
        liked_row = np.asarray(self._liked[user_idx].todense(), dtype=np.float32).ravel()
        # Score = item_sim @ liked_row
        return self._item_sim @ liked_row
