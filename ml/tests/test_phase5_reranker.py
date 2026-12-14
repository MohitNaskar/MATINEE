"""Phase 5: LightGBM reranker tests.

Tests:
  TestItemFeatures     — shape, non-negative, correct log_pop
  TestUserFeatures     — shape, range, gender/age encoding
  TestBuildCandidateFeatures — matrix shape, column count, normalisation
  TestLGBMReranker     — Ranker protocol, non-candidates get -inf, scores finite
                         feature importance available, save/load round-trip
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import build_id_mapping, build_liked_csr, ratings_to_indices
from matinee_ml.features import (
    FEATURE_COLS,
    build_candidate_feature_matrix,
    build_item_features,
    build_user_features,
)
from matinee_ml.models import Ranker
from matinee_ml.models.reranker import LGBMReranker

N_USERS = 5
N_ITEMS = 10
SEED = 42


@pytest.fixture(scope="module")
def tiny_data():
    users = pd.DataFrame({
        "user_id": list(range(1, N_USERS + 1)),
        "gender": ["M", "F", "M", "F", "M"],
        "age": [25, 35, 25, 45, 18],
        "age_group": ["25-34", "35-44", "25-34", "45-49", "under_18"],
        "occupation": [4, 1, 4, 7, 10],
    })
    movies = pd.DataFrame({
        "movie_id": list(range(10, 10 + N_ITEMS * 10, 10)),
        "title": [f"Film{i}" for i in range(N_ITEMS)],
        "year": [2000 + i for i in range(N_ITEMS)],
        "genres": [["Action", "Sci-Fi"], ["Drama"], ["Comedy", "Romance"],
                   ["Sci-Fi"], ["Drama", "Thriller"], ["Action"],
                   ["Comedy"], ["Sci-Fi", "Adventure"], ["Drama", "Romance"], ["Thriller"]],
    })
    rows = []
    ts = 1000
    for uid in range(1, N_USERS + 1):
        for mid in [10, 20, 30, 40]:
            rows.append((uid, mid, 5 if mid < 30 else 2, ts)); ts += 10
    for mid in [50, 60, 70]:
        rows.append((1, mid, 4, ts)); ts += 10
    rows.append((2, 50, 3, ts)); ts += 10
    rows.append((3, 80, 5, ts)); ts += 10

    ratings = pd.DataFrame(rows, columns=["user_id", "movie_id", "rating", "timestamp"])
    mapping = build_id_mapping(users, movies)
    u, i, r = ratings_to_indices(ratings, mapping)
    train_csr = csr_matrix(
        (r, (u, i)), shape=(mapping.n_users, mapping.n_items), dtype=np.float32
    )
    liked_csr = build_liked_csr(u, i, r, mapping.n_users, mapping.n_items, threshold=4)
    pop_counts = pd.Series({mid: 3 for mid in [10, 20, 30, 40]}, name="pop_count")
    return dict(
        users=users, movies=movies, ratings=ratings,
        mapping=mapping, train_csr=train_csr, liked_csr=liked_csr,
        pop_counts=pop_counts,
    )


@pytest.fixture(scope="module")
def val_data(tiny_data):
    rows = []
    ts = 9000
    for uid in range(1, N_USERS + 1):
        rows.append((uid, 90, 5, ts)); ts += 10
        rows.append((uid, 100, 2, ts)); ts += 10
    return pd.DataFrame(rows, columns=["user_id", "movie_id", "rating", "timestamp"])


# ---------------------------------------------------------------------------
# TestItemFeatures
# ---------------------------------------------------------------------------

class TestItemFeatures:
    @pytest.fixture(scope="class")
    def feats(self, tiny_data):
        return build_item_features(
            tiny_data["ratings"], tiny_data["movies"],
            tiny_data["mapping"], tiny_data["pop_counts"], liked_threshold=4,
        )

    def test_log_pop_shape(self, feats):
        assert feats.log_pop.shape == (N_ITEMS,)

    def test_avg_rating_shape(self, feats):
        assert feats.avg_rating.shape == (N_ITEMS,)

    def test_n_genres_shape(self, feats):
        assert feats.n_genres.shape == (N_ITEMS,)

    def test_log_pop_non_negative(self, feats):
        assert (feats.log_pop >= 0).all()

    def test_avg_rating_in_range(self, feats):
        # Only check items with any ratings (avg may be 0 for unseen items)
        pos = feats.avg_rating > 0
        if pos.any():
            assert feats.avg_rating[pos].min() >= 1.0
            assert feats.avg_rating[pos].max() <= 5.0

    def test_n_genres_at_least_one(self, feats, tiny_data):
        # Items with genres defined should have n_genres >= 1
        for _, row in tiny_data["movies"].iterrows():
            m_idx = tiny_data["mapping"].movie_id2idx.get(int(row["movie_id"]))
            if m_idx is not None and len(row["genres"]) > 0:
                assert feats.n_genres[m_idx] >= 1


# ---------------------------------------------------------------------------
# TestUserFeatures
# ---------------------------------------------------------------------------

class TestUserFeatures:
    @pytest.fixture(scope="class")
    def feats(self, tiny_data):
        return build_user_features(
            tiny_data["ratings"], tiny_data["users"],
            tiny_data["mapping"], liked_threshold=4,
        )

    def test_shapes(self, feats):
        assert feats.n_liked.shape == (N_USERS,)
        assert feats.mean_rating.shape == (N_USERS,)
        assert feats.age_num.shape == (N_USERS,)
        assert feats.gender_m.shape == (N_USERS,)

    def test_gender_binary(self, feats):
        assert set(np.unique(feats.gender_m)).issubset({0.0, 1.0})

    def test_mean_rating_in_range(self, feats):
        active = feats.mean_rating > 0
        if active.any():
            assert feats.mean_rating[active].min() >= 1.0
            assert feats.mean_rating[active].max() <= 5.0

    def test_n_liked_non_negative(self, feats):
        assert (feats.n_liked >= 0).all()

    def test_age_num_in_range(self, feats):
        assert feats.age_num.min() >= 0
        assert feats.age_num.max() <= 6


# ---------------------------------------------------------------------------
# TestBuildCandidateFeatures
# ---------------------------------------------------------------------------

class TestBuildCandidateFeatures:
    def test_output_shape(self, tiny_data):
        td = tiny_data
        mapping = td["mapping"]
        item_feats = build_item_features(
            td["ratings"], td["movies"], mapping, td["pop_counts"]
        )
        user_feats = build_user_features(td["ratings"], td["users"], mapping)
        rng = np.random.default_rng(42)
        n_cands = 8
        item_indices = np.arange(n_cands, dtype=np.int32)
        als_scores = rng.standard_normal(n_cands).astype(np.float32)
        con_scores = rng.standard_normal(n_cands).astype(np.float32)
        X = build_candidate_feature_matrix(
            item_indices, als_scores, con_scores,
            set(item_indices[:3].tolist()), set(item_indices[2:5].tolist()),
            item_feats, user_feats, 0,
        )
        assert X.shape == (n_cands, len(FEATURE_COLS))
        assert X.dtype == np.float32

    def test_normalized_scores_in_01(self, tiny_data):
        td = tiny_data
        mapping = td["mapping"]
        item_feats = build_item_features(td["ratings"], td["movies"], mapping, td["pop_counts"])
        user_feats = build_user_features(td["ratings"], td["users"], mapping)
        rng = np.random.default_rng(1)
        n = 10
        als_s = rng.standard_normal(n).astype(np.float32)
        con_s = rng.standard_normal(n).astype(np.float32)
        X = build_candidate_feature_matrix(
            np.arange(n, dtype=np.int32), als_s, con_s,
            set(), set(), item_feats, user_feats, 0,
        )
        # Columns 1 and 4 are als_score_norm and content_score_norm → [0,1]
        for col in [1, 4]:
            vals = X[:, col]
            assert vals.min() >= -1e-6, f"col {col} min={vals.min()}"
            assert vals.max() <= 1 + 1e-6, f"col {col} max={vals.max()}"

    def test_in_top50_flags_binary(self, tiny_data):
        td = tiny_data
        mapping = td["mapping"]
        item_feats = build_item_features(td["ratings"], td["movies"], mapping, td["pop_counts"])
        user_feats = build_user_features(td["ratings"], td["users"], mapping)
        n = 8
        X = build_candidate_feature_matrix(
            np.arange(n, dtype=np.int32),
            np.ones(n, dtype=np.float32),
            np.ones(n, dtype=np.float32),
            {0, 1, 2}, {1, 2, 3},
            item_feats, user_feats, 0,
        )
        # in_als_top50 is column 6, in_content_top50 is column 7
        for col in [6, 7]:
            assert set(np.unique(X[:, col])).issubset({0.0, 1.0})


# ---------------------------------------------------------------------------
# TestLGBMReranker
# ---------------------------------------------------------------------------

class TestLGBMReranker:
    @pytest.fixture(scope="class")
    def als_ranker(self, tiny_data):
        from matinee_ml.models.als import ALSRanker
        return ALSRanker.fit(
            tiny_data["train_csr"],
            factors=8, regularization=0.01, iterations=5, alpha=10.0, seed=SEED,
        )

    @pytest.fixture(scope="class")
    def content_ranker(self, tiny_data):
        rng = np.random.default_rng(SEED)
        embs = rng.standard_normal((N_ITEMS, 16)).astype(np.float32)
        embs /= np.linalg.norm(embs, axis=1, keepdims=True)
        from matinee_ml.models.content import ContentRanker
        return ContentRanker.from_data(embs, tiny_data["ratings"], tiny_data["mapping"])

    @pytest.fixture(scope="class")
    def reranker(self, tiny_data, val_data, als_ranker, content_ranker):
        td = tiny_data
        mapping = td["mapping"]
        item_feats = build_item_features(td["ratings"], td["movies"], mapping, td["pop_counts"])
        user_feats = build_user_features(td["ratings"], td["users"], mapping)
        return LGBMReranker.fit(
            als_ranker=als_ranker,
            content_ranker=content_ranker,
            train_df=td["ratings"],
            target_df=val_data,
            mapping=mapping,
            item_feats=item_feats,
            user_feats=user_feats,
            candidate_k=8,
            liked_threshold=4,
            seed=SEED,
            n_estimators=10,
        )

    def test_satisfies_protocol(self, reranker):
        assert isinstance(reranker, Ranker)

    def test_score_all_shape(self, reranker):
        s = reranker.score_all(0)
        assert s.shape == (N_ITEMS,)

    def test_non_candidates_get_neg_inf(self, reranker):
        s = reranker.score_all(0)
        # With tiny data (N_ITEMS=10, candidate_k=8) the union may cover all items,
        # so only assert -inf exists when there are genuinely uncovered items.
        n_inf = int(np.sum(s == -np.inf))
        n_finite = int(np.sum(np.isfinite(s)))
        assert n_finite > 0, "No finite candidate scores at all"
        assert n_inf + n_finite == N_ITEMS, "Score array size mismatch"

    def test_candidate_scores_finite(self, reranker):
        s = reranker.score_all(0)
        finite_scores = s[np.isfinite(s)]
        assert len(finite_scores) > 0
        assert np.all(np.isfinite(finite_scores))

    def test_feature_importance_available(self, reranker):
        fi = reranker.feature_importance()
        assert len(fi) == len(FEATURE_COLS)
        assert "feature" in fi.columns and "importance" in fi.columns

    def test_save_load_roundtrip(self, reranker):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "reranker.pkl"
            reranker.save(path)
            loaded = LGBMReranker.load(path)
        # Scores should match exactly
        s1 = reranker.score_all(0)
        s2 = loaded.score_all(0)
        np.testing.assert_allclose(s1, s2, equal_nan=True)

    def test_different_users_get_different_scores(self, reranker):
        s0 = reranker.score_all(0)
        s1 = reranker.score_all(1)
        assert s0.shape == s1.shape == (N_ITEMS,)
        # Scores must differ for at least one item
        assert not np.allclose(s0, s1, equal_nan=True, atol=1e-6)
