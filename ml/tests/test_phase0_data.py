"""Phase 0 tests: data loading, ID mapping, splits, and loader parity with backend."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

# Allow importing matinee_ml from the src tree
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from matinee_ml.data import (
    IdMapping,
    build_id_mapping,
    build_csr,
    build_liked_csr,
    cold_split,
    ratings_to_indices,
    temporal_split,
)
from matinee_ml.utils import file_hash, seed_everything


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def tiny_users() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "user_id": [1, 2, 3, 4, 5],
            "gender": ["M", "F", "M", "F", "M"],
            "age": [25, 35, 18, 45, 25],
            "age_group": ["25-34", "35-44", "18-24", "45-49", "25-34"],
            "occupation": [4, 1, 10, 7, 12],
        }
    )


@pytest.fixture(scope="module")
def tiny_movies() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "movie_id": [10, 20, 30, 40, 50],
            "title": ["A", "B", "C", "D", "E"],
            "year": [2000, 2001, 2002, 2003, 2004],
            "genres": [["Action"], ["Drama"], ["Sci-Fi"], ["Comedy"], ["Thriller"]],
        }
    )


@pytest.fixture(scope="module")
def tiny_ratings() -> pd.DataFrame:
    rows = [
        (1, 10, 5, 100), (1, 20, 4, 200), (1, 30, 3, 300), (1, 40, 2, 400), (1, 50, 1, 500),
        (2, 10, 1, 110), (2, 20, 5, 210), (2, 30, 4, 310), (2, 40, 3, 410), (2, 50, 2, 510),
        (3, 10, 3, 120), (3, 20, 2, 220), (3, 30, 5, 320), (3, 40, 4, 420), (3, 50, 3, 520),
        (4, 10, 4, 130), (4, 20, 3, 230), (4, 30, 2, 330), (4, 40, 5, 430), (4, 50, 1, 530),
        (5, 10, 2, 140), (5, 20, 1, 240), (5, 30, 3, 340), (5, 40, 4, 440), (5, 50, 5, 540),
    ]
    return pd.DataFrame(rows, columns=["user_id", "movie_id", "rating", "timestamp"])


# ---------------------------------------------------------------------------
# ID Mapping
# ---------------------------------------------------------------------------

class TestIdMapping:
    def test_round_trip_user(self, tiny_users, tiny_movies):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        for uid in tiny_users["user_id"]:
            idx = mapping.user_id2idx[uid]
            assert mapping.idx2user_id[idx] == uid

    def test_round_trip_movie(self, tiny_users, tiny_movies):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        for mid in tiny_movies["movie_id"]:
            idx = mapping.movie_id2idx[mid]
            assert mapping.idx2movie_id[idx] == mid

    def test_contiguous_indices(self, tiny_users, tiny_movies):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        assert set(mapping.user_id2idx.values()) == set(range(5))
        assert set(mapping.movie_id2idx.values()) == set(range(5))

    def test_save_load(self, tmp_path, tiny_users, tiny_movies):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        p = tmp_path / "mapping.json"
        mapping.save(p)
        reloaded = IdMapping.load(p)
        assert reloaded.user_id2idx == mapping.user_id2idx
        assert reloaded.movie_id2idx == mapping.movie_id2idx
        assert reloaded.idx2user_id == mapping.idx2user_id
        assert reloaded.idx2movie_id == mapping.idx2movie_id

    def test_n_users_n_items(self, tiny_users, tiny_movies):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        assert mapping.n_users == 5
        assert mapping.n_items == 5


# ---------------------------------------------------------------------------
# Splits
# ---------------------------------------------------------------------------

class TestTemporalSplit:
    def test_sizes(self, tiny_ratings):
        train, val, test = temporal_split(tiny_ratings, val_frac=0.2, test_frac=0.2)
        total = len(train) + len(val) + len(test)
        assert total == len(tiny_ratings)

    def test_no_overlap(self, tiny_ratings):
        train, val, test = temporal_split(tiny_ratings, val_frac=0.2, test_frac=0.2)
        # Each (user_id, movie_id) pair in train should not appear in val or test
        train_pairs = set(zip(train["user_id"], train["movie_id"]))
        val_pairs = set(zip(val["user_id"], val["movie_id"]))
        test_pairs = set(zip(test["user_id"], test["movie_id"]))
        assert not (train_pairs & val_pairs)
        assert not (train_pairs & test_pairs)
        assert not (val_pairs & test_pairs)

    def test_temporal_order(self, tiny_ratings):
        """For every warm user, all val/test timestamps must be >= max train timestamp."""
        train, val, test = temporal_split(tiny_ratings, val_frac=0.2, test_frac=0.2)
        max_train_ts = train.groupby("user_id")["timestamp"].max()
        for uid, grp in val.groupby("user_id"):
            if uid in max_train_ts.index:
                assert (grp["timestamp"] >= max_train_ts[uid]).all()
        for uid, grp in test.groupby("user_id"):
            if uid in max_train_ts.index:
                assert (grp["timestamp"] >= max_train_ts[uid]).all()


class TestColdSplit:
    def test_no_warm_cold_overlap(self, tiny_users, tiny_ratings):
        warm_u, cold_u, warm_r, cold_r = cold_split(
            tiny_users, tiny_ratings, cold_frac=0.2, seed=42
        )
        warm_ids = set(warm_u["user_id"])
        cold_ids = set(cold_u["user_id"])
        assert warm_ids.isdisjoint(cold_ids)
        assert warm_ids | cold_ids == set(tiny_users["user_id"])

    def test_ratings_partition(self, tiny_users, tiny_ratings):
        warm_u, cold_u, warm_r, cold_r = cold_split(
            tiny_users, tiny_ratings, cold_frac=0.4, seed=42
        )
        cold_ids = set(cold_u["user_id"])
        # Cold ratings must only be from cold users
        assert set(cold_r["user_id"]).issubset(cold_ids)
        # Warm ratings must not contain cold user data
        assert set(warm_r["user_id"]).isdisjoint(cold_ids)

    def test_total_coverage(self, tiny_users, tiny_ratings):
        warm_u, cold_u, warm_r, cold_r = cold_split(
            tiny_users, tiny_ratings, cold_frac=0.4, seed=42
        )
        assert len(warm_r) + len(cold_r) == len(tiny_ratings)


# ---------------------------------------------------------------------------
# CSR matrix
# ---------------------------------------------------------------------------

class TestCSR:
    def test_shape(self, tiny_users, tiny_movies, tiny_ratings):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        u, i, r = ratings_to_indices(tiny_ratings, mapping)
        mat = build_csr(u, i, r, mapping.n_users, mapping.n_items)
        assert mat.shape == (5, 5)

    def test_values(self, tiny_users, tiny_movies, tiny_ratings):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        u, i, r = ratings_to_indices(tiny_ratings, mapping)
        mat = build_csr(u, i, r, mapping.n_users, mapping.n_items)
        # user_id=1, movie_id=10 → rating=5 (first row)
        u_idx = mapping.user_id2idx[1]
        m_idx = mapping.movie_id2idx[10]
        assert mat[u_idx, m_idx] == pytest.approx(5.0)

    def test_liked_csr(self, tiny_users, tiny_movies, tiny_ratings):
        mapping = build_id_mapping(tiny_users, tiny_movies)
        u, i, r = ratings_to_indices(tiny_ratings, mapping)
        mat = build_liked_csr(u, i, r, mapping.n_users, mapping.n_items, threshold=4)
        # user_id=1, movie_id=30 → rating=3 → NOT liked
        u_idx = mapping.user_id2idx[1]
        m_idx30 = mapping.movie_id2idx[30]
        assert mat[u_idx, m_idx30] == 0.0
        # user_id=1, movie_id=10 → rating=5 → liked
        m_idx10 = mapping.movie_id2idx[10]
        assert mat[u_idx, m_idx10] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Utils
# ---------------------------------------------------------------------------

class TestUtils:
    def test_seed_everything_reproducible(self):
        seed_everything(42)
        a = np.random.rand(5)
        seed_everything(42)
        b = np.random.rand(5)
        np.testing.assert_array_equal(a, b)

    def test_file_hash(self, tmp_path):
        p = tmp_path / "test.txt"
        p.write_bytes(b"hello world")
        h1 = file_hash(p)
        h2 = file_hash(p)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex

    def test_file_hash_different_files(self, tmp_path):
        p1 = tmp_path / "a.txt"
        p2 = tmp_path / "b.txt"
        p1.write_bytes(b"hello")
        p2.write_bytes(b"world")
        assert file_hash(p1) != file_hash(p2)


# ---------------------------------------------------------------------------
# Loader parity with backend/data.py
# ---------------------------------------------------------------------------

class TestLoaderParityWithBackend:
    """Verify matinee_ml.data.load_ml1m matches backend/data.load_ml1m."""

    @pytest.mark.skipif(
        not (Path(__file__).resolve().parents[2] / "backend/data/ml-1m/ratings.dat").exists(),
        reason="ML-1M data not downloaded",
    )
    def test_same_shape(self):
        import importlib.util

        from matinee_ml.data import load_ml1m as ml_load

        ml_users, ml_movies, ml_ratings = ml_load()

        # Load backend/data.py by file path to avoid name collision with matinee_ml.data
        backend_data_path = Path(__file__).resolve().parents[2] / "backend" / "data.py"
        spec = importlib.util.spec_from_file_location("_backend_data", backend_data_path)
        backend_mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(backend_mod)  # type: ignore[union-attr]
        be_users, be_movies, be_ratings = backend_mod.load_ml1m()

        assert ml_ratings.shape == be_ratings.shape
        assert ml_users.shape == be_users.shape
        assert ml_movies.shape == be_movies.shape
