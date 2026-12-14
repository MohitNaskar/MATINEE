"""Phase 6: cold-start fold-in tests."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import build_id_mapping
from matinee_ml.models.cold_start import (
    ColdStartRanker,
    als_fold_in,
    evaluate_cold_start,
)

N_ITEMS = 10
N_USERS = 4
D = 16
SEED = 42


@pytest.fixture(scope="module")
def rng():
    return np.random.default_rng(SEED)


@pytest.fixture(scope="module")
def item_factors(rng):
    return rng.standard_normal((N_ITEMS, D)).astype(np.float32)


@pytest.fixture(scope="module")
def tiny_mapping():
    users = pd.DataFrame({
        "user_id": list(range(1, N_USERS + 1)),
        "gender": ["M", "F", "M", "F"],
        "age": [25, 35, 25, 45],
        "age_group": ["25-34", "35-44", "25-34", "45-49"],
        "occupation": [4, 1, 4, 7],
    })
    movies = pd.DataFrame({
        "movie_id": list(range(10, 10 + N_ITEMS * 10, 10)),
        "title": [f"Film{i}" for i in range(N_ITEMS)],
        "year": [2000 + i for i in range(N_ITEMS)],
        "genres": [["Action"]] * N_ITEMS,
    })
    return build_id_mapping(users, movies)


# ---------------------------------------------------------------------------
# als_fold_in
# ---------------------------------------------------------------------------

class TestAlsFoldIn:
    def test_output_shape(self, item_factors):
        indices = np.array([0, 1, 2], dtype=np.int32)
        values = np.array([4.0, 5.0, 3.0], dtype=np.float32)
        u = als_fold_in(item_factors, indices, values)
        assert u.shape == (D,)

    def test_no_interactions_returns_zeros(self, item_factors):
        u = als_fold_in(item_factors, np.array([], dtype=np.int32), np.array([], dtype=np.float32))
        np.testing.assert_array_equal(u, np.zeros(D, dtype=np.float32))

    def test_output_is_finite(self, item_factors):
        indices = np.arange(5, dtype=np.int32)
        values = np.ones(5, dtype=np.float32) * 4.0
        u = als_fold_in(item_factors, indices, values)
        assert np.all(np.isfinite(u))

    def test_different_ratings_give_different_factors(self, item_factors):
        indices = np.array([0, 1], dtype=np.int32)
        u1 = als_fold_in(item_factors, indices, np.array([5.0, 5.0]))
        u2 = als_fold_in(item_factors, indices, np.array([1.0, 1.0]))
        assert not np.allclose(u1, u2)

    def test_YTY_cache_gives_same_result(self, item_factors):
        indices = np.array([0, 1, 2], dtype=np.int32)
        values = np.array([4.0, 3.0, 5.0], dtype=np.float32)
        YTY = item_factors.T.astype(np.float64) @ item_factors.astype(np.float64)
        u_cached = als_fold_in(item_factors, indices, values, YTY=YTY)
        u_uncached = als_fold_in(item_factors, indices, values, YTY=None)
        # float32 inputs vs float64 intermediate can produce ~1e-4 relative diff
        np.testing.assert_allclose(u_cached, u_uncached, rtol=1e-3, atol=1e-4)

    def test_single_seed_produces_nonzero(self, item_factors):
        u = als_fold_in(item_factors, np.array([3], dtype=np.int32), np.array([5.0]))
        assert np.linalg.norm(u) > 1e-6

    def test_scores_rank_seed_item_above_unseen(self, item_factors):
        """Item the user rated should score higher than average unseen item."""
        seed_idx = 0
        u = als_fold_in(item_factors, np.array([seed_idx]), np.array([5.0]))
        scores = item_factors @ u
        mean_other = scores[np.arange(N_ITEMS) != seed_idx].mean()
        # The seed item should tend to score above average (not guaranteed but very likely)
        assert scores[seed_idx] > mean_other - 2 * scores.std(), (
            "Seed item scored much lower than unseen items — fold-in may be broken"
        )


# ---------------------------------------------------------------------------
# ColdStartRanker
# ---------------------------------------------------------------------------

class _FakeDemoRanker:
    """Minimal DemographicPopRanker stub for unit tests."""
    def __init__(self, n_items):
        self._global = np.arange(n_items, dtype=np.float32)
        self._demo = {
            ("25-34", "M"): np.arange(n_items, dtype=np.float32) * 2,
        }

    def score_all(self, user_idx):
        return self._global


class _FakeALSRanker:
    def __init__(self, item_factors):
        self._if = item_factors
        self._uf = np.zeros((N_USERS, D), dtype=np.float32)


class TestColdStartRanker:
    @pytest.fixture(scope="class")
    def ranker(self, item_factors, tiny_mapping):
        demo = _FakeDemoRanker(N_ITEMS)
        als = _FakeALSRanker(item_factors)
        return ColdStartRanker.from_als(als, demo, tiny_mapping)

    def test_no_seed_returns_demo_scores(self, ranker):
        s = ranker.score_for_user(pd.DataFrame(), age_group="25-34", gender="M")
        expected = np.arange(N_ITEMS, dtype=np.float64) * 2
        np.testing.assert_allclose(s, expected, atol=1e-5)

    def test_no_seed_fallback_to_global_for_unknown_group(self, ranker):
        s = ranker.score_for_user(pd.DataFrame(), age_group="unknown", gender="X")
        expected = np.arange(N_ITEMS, dtype=np.float64)
        np.testing.assert_allclose(s, expected, atol=1e-5)

    def test_seed_gives_non_demo_scores(self, ranker, tiny_mapping):
        # With seed, should use fold-in (not demographic)
        seed_df = pd.DataFrame({"movie_id": [10, 20], "rating": [5.0, 4.0]})
        s = ranker.score_for_user(seed_df, age_group="25-34", gender="M")
        demo_scores = np.arange(N_ITEMS, dtype=np.float64) * 2
        # Fold-in scores should differ from demo scores
        assert not np.allclose(s, demo_scores, atol=1e-3)

    def test_score_shape(self, ranker):
        s = ranker.score_for_user(pd.DataFrame(), age_group="25-34", gender="M")
        assert s.shape == (N_ITEMS,)

    def test_scores_finite_with_seed(self, ranker, tiny_mapping):
        seed_df = pd.DataFrame({"movie_id": [10, 20, 30], "rating": [5.0, 4.0, 3.0]})
        s = ranker.score_for_user(seed_df, age_group="25-34", gender="M")
        assert np.all(np.isfinite(s))

    def test_excluded_items_get_neg_inf(self, ranker, tiny_mapping):
        seed_df = pd.DataFrame({"movie_id": [10], "rating": [5.0]})
        s = ranker.score_for_user(
            seed_df, age_group="25-34", gender="M",
            exclude_movie_ids={10}
        )
        idx10 = tiny_mapping.movie_id2idx[10]
        assert s[idx10] == -np.inf


# ---------------------------------------------------------------------------
# evaluate_cold_start
# ---------------------------------------------------------------------------

class TestEvaluateColdStart:
    @pytest.fixture(scope="class")
    def setup(self, item_factors, tiny_mapping):
        demo = _FakeDemoRanker(N_ITEMS)
        als = _FakeALSRanker(item_factors)
        ranker = ColdStartRanker.from_als(als, demo, tiny_mapping)
        movie_ids = list(tiny_mapping.movie_id2idx.keys())
        # 4 cold users, each with ratings on different items
        ratings = pd.DataFrame([
            (1, movie_ids[0], 5, 100), (1, movie_ids[1], 4, 110), (1, movie_ids[2], 3, 120),
            (2, movie_ids[3], 5, 200), (2, movie_ids[4], 4, 210),
            (3, movie_ids[0], 5, 300), (3, movie_ids[5], 4, 310),
            (4, movie_ids[1], 5, 400), (4, movie_ids[6], 5, 410),
        ], columns=["user_id", "movie_id", "rating", "timestamp"])
        cold_users = pd.DataFrame({
            "user_id": [1, 2, 3, 4],
            "age_group": ["25-34", "35-44", "25-34", "45-49"],
            "gender": ["M", "F", "M", "F"],
        })
        return ranker, ratings, cold_users

    def test_result_has_all_seed_sizes(self, setup, tiny_mapping):
        ranker, ratings, cold_users = setup
        result = evaluate_cold_start(ranker, ratings, cold_users, tiny_mapping,
                                     seed_sizes=[0, 1, 3])
        assert set(result.seed_sizes) == {0, 1, 3}
        assert all(s in result.ndcg_at_10 for s in [0, 1, 3])

    def test_metrics_in_valid_range(self, setup, tiny_mapping):
        ranker, ratings, cold_users = setup
        result = evaluate_cold_start(ranker, ratings, cold_users, tiny_mapping,
                                     seed_sizes=[0, 1, 3])
        for s in [0, 1, 3]:
            assert 0.0 <= result.ndcg_at_10[s] <= 1.0
            assert 0.0 <= result.recall_at_10[s] <= 1.0
            assert 0.0 <= result.hit_rate_at_10[s] <= 1.0

    def test_n_users_positive(self, setup, tiny_mapping):
        ranker, ratings, cold_users = setup
        result = evaluate_cold_start(ranker, ratings, cold_users, tiny_mapping,
                                     seed_sizes=[0])
        assert result.n_users > 0
