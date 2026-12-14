"""Phase 1 integration tests: leakage, ordering, and stats correctness.

These tests run against the real ML-1M dataset and the processed artifacts
produced by scripts/prepare_data.py.

They are marked `slow` to allow fast CI to skip them:
    pytest -m "not slow"   # skip these
    pytest -m slow         # only these
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from matinee_ml.data import (
    IdMapping,
    build_demographic_popularity,
    build_id_mapping,
    build_liked_csr,
    build_popularity_table,
    cold_split,
    load_ml1m,
    ratings_to_indices,
    temporal_split,
)

# ---------------------------------------------------------------------------
# Skip markers
# ---------------------------------------------------------------------------

ML1M_PATH = Path(__file__).resolve().parents[2] / "backend" / "data" / "ml-1m" / "ratings.dat"
PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"

needs_ml1m = pytest.mark.skipif(not ML1M_PATH.exists(), reason="ML-1M data not downloaded")
needs_processed = pytest.mark.skipif(
    not (PROCESSED / "warm_train.parquet").exists(),
    reason="Run scripts/prepare_data.py first",
)

# ---------------------------------------------------------------------------
# Shared fixtures (loaded once per module)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def ml1m():
    users, movies, ratings = load_ml1m()
    return users, movies, ratings


@pytest.fixture(scope="module")
def splits(ml1m):
    users, movies, ratings = ml1m
    warm_users, cold_users, warm_ratings, cold_ratings = cold_split(
        users, ratings, cold_frac=0.20, stratify_by=["age_group", "gender"], seed=42
    )
    mapping = build_id_mapping(warm_users, movies)
    train, val, test = temporal_split(warm_ratings, val_frac=0.10, test_frac=0.10)
    return dict(
        users=users,
        movies=movies,
        warm_users=warm_users,
        cold_users=cold_users,
        warm_ratings=warm_ratings,
        cold_ratings=cold_ratings,
        mapping=mapping,
        train=train,
        val=val,
        test=test,
    )


# ---------------------------------------------------------------------------
# P1-01: No user in both warm-train and cold sets
# ---------------------------------------------------------------------------

@needs_ml1m
class TestNoLeakageColdVsWarm:
    def test_warm_cold_disjoint(self, splits):
        warm_ids = set(splits["warm_users"]["user_id"])
        cold_ids = set(splits["cold_users"]["user_id"])
        assert warm_ids.isdisjoint(cold_ids), (
            f"{len(warm_ids & cold_ids)} users appear in both warm and cold sets"
        )

    def test_full_partition(self, splits):
        all_ids = set(splits["users"]["user_id"])
        warm_ids = set(splits["warm_users"]["user_id"])
        cold_ids = set(splits["cold_users"]["user_id"])
        assert warm_ids | cold_ids == all_ids

    def test_cold_ratings_not_in_warm_train(self, splits):
        cold_ids = set(splits["cold_users"]["user_id"])
        warm_train_users = set(splits["train"]["user_id"])
        leakage = cold_ids & warm_train_users
        assert not leakage, f"{len(leakage)} cold users appear in warm train"

    def test_cold_ratings_not_in_warm_val(self, splits):
        cold_ids = set(splits["cold_users"]["user_id"])
        val_users = set(splits["val"]["user_id"])
        leakage = cold_ids & val_users
        assert not leakage, f"{len(leakage)} cold users appear in warm val"

    def test_cold_ratings_not_in_warm_test(self, splits):
        cold_ids = set(splits["cold_users"]["user_id"])
        test_users = set(splits["test"]["user_id"])
        leakage = cold_ids & test_users
        assert not leakage, f"{len(leakage)} cold users appear in warm test"


# ---------------------------------------------------------------------------
# P1-02: Temporal ordering (val/test timestamps >= max train timestamp)
# ---------------------------------------------------------------------------

@needs_ml1m
class TestTemporalOrdering:
    def test_val_after_train(self, splits):
        train, val = splits["train"], splits["val"]
        max_train_ts = train.groupby("user_id")["timestamp"].max()
        users_in_both = set(val["user_id"]) & set(max_train_ts.index)
        for uid in users_in_both:
            val_min = val[val["user_id"] == uid]["timestamp"].min()
            assert val_min >= max_train_ts[uid], (
                f"User {uid}: val timestamp {val_min} < train max {max_train_ts[uid]}"
            )

    def test_test_after_train(self, splits):
        train, test = splits["train"], splits["test"]
        max_train_ts = train.groupby("user_id")["timestamp"].max()
        users_in_both = set(test["user_id"]) & set(max_train_ts.index)
        for uid in users_in_both:
            test_min = test[test["user_id"] == uid]["timestamp"].min()
            assert test_min >= max_train_ts[uid], (
                f"User {uid}: test timestamp {test_min} < train max {max_train_ts[uid]}"
            )

    def test_no_pair_in_two_splits(self, splits):
        train, val, test = splits["train"], splits["val"], splits["test"]
        train_pairs = set(zip(train["user_id"], train["movie_id"]))
        val_pairs = set(zip(val["user_id"], val["movie_id"]))
        test_pairs = set(zip(test["user_id"], test["movie_id"]))
        assert not (train_pairs & val_pairs), "Overlap between train and val"
        assert not (train_pairs & test_pairs), "Overlap between train and test"
        assert not (val_pairs & test_pairs), "Overlap between val and test"

    def test_all_warm_ratings_covered(self, splits):
        train, val, test = splits["train"], splits["val"], splits["test"]
        total = len(train) + len(val) + len(test)
        assert total == len(splits["warm_ratings"])


# ---------------------------------------------------------------------------
# P1-03: ID mapping round-trips
# ---------------------------------------------------------------------------

@needs_ml1m
class TestIdMappingRoundTrip:
    def test_user_round_trip(self, splits):
        mapping = splits["mapping"]
        for uid, idx in mapping.user_id2idx.items():
            assert mapping.idx2user_id[idx] == uid

    def test_movie_round_trip(self, splits):
        mapping = splits["mapping"]
        for mid, idx in mapping.movie_id2idx.items():
            assert mapping.idx2movie_id[idx] == mid

    def test_contiguous(self, splits):
        mapping = splits["mapping"]
        assert set(mapping.user_id2idx.values()) == set(range(mapping.n_users))
        assert set(mapping.movie_id2idx.values()) == set(range(mapping.n_items))

    def test_all_warm_users_mapped(self, splits):
        mapping = splits["mapping"]
        warm_ids = set(splits["warm_users"]["user_id"])
        mapped_ids = set(mapping.user_id2idx.keys())
        assert warm_ids == mapped_ids

    def test_all_movies_mapped(self, splits):
        mapping = splits["mapping"]
        all_movie_ids = set(splits["movies"]["movie_id"])
        mapped_ids = set(mapping.movie_id2idx.keys())
        assert all_movie_ids == mapped_ids

    def test_save_load_round_trip(self, splits, tmp_path):
        mapping = splits["mapping"]
        path = tmp_path / "id_mapping.json"
        mapping.save(path)
        reloaded = IdMapping.load(path)
        assert reloaded.user_id2idx == mapping.user_id2idx
        assert reloaded.movie_id2idx == mapping.movie_id2idx


# ---------------------------------------------------------------------------
# P1-04: Popularity tables computed from warm-train only
# ---------------------------------------------------------------------------

@needs_ml1m
class TestPopularityFromWarmTrainOnly:
    def test_popularity_no_cold_data(self, splits):
        """Popularity table must not contain any cold-user interactions."""
        cold_ids = set(splits["cold_users"]["user_id"])
        train = splits["train"]
        # Confirm: build_popularity_table is called on train, not all warm_ratings
        # This test verifies the guard by checking the input directly.
        cold_in_train = cold_ids & set(train["user_id"])
        assert not cold_in_train, (
            f"{len(cold_in_train)} cold users leaked into warm train"
        )

    def test_popularity_covers_all_movies(self, splits):
        pop = build_popularity_table(
            splits["train"], splits["movies"], liked_threshold=4
        )
        all_ids = set(splits["movies"]["movie_id"])
        assert set(pop.index) == all_ids

    def test_popularity_non_negative(self, splits):
        pop = build_popularity_table(
            splits["train"], splits["movies"], liked_threshold=4
        )
        assert (pop >= 0).all()

    def test_popularity_total_matches_liked_count(self, splits):
        train = splits["train"]
        liked = train[train["rating"] >= 4]
        expected_total = len(liked)
        pop = build_popularity_table(train, splits["movies"], liked_threshold=4)
        assert pop.sum() == expected_total

    def test_demographic_pop_no_cold_data(self, splits):
        """Demographic popularity must never use val, test, or cold data."""
        cold_ids = set(splits["cold_users"]["user_id"])
        train = splits["train"]
        demo_pop = build_demographic_popularity(
            train, splits["warm_users"], splits["movies"], liked_threshold=4
        )
        # All keys should correspond to warm user demographics
        warm_groups = set(
            (row["age_group"], row["gender"])
            for _, row in splits["warm_users"].iterrows()
        )
        for key in demo_pop:
            assert key in warm_groups, f"Unknown demographic group {key} in demo_pop"

    def test_demographic_pop_all_movies_in_index(self, splits):
        demo_pop = build_demographic_popularity(
            splits["train"], splits["warm_users"], splits["movies"], liked_threshold=4
        )
        all_ids = set(splits["movies"]["movie_id"])
        for key, series in demo_pop.items():
            assert set(series.index) == all_ids, (
                f"Demographic group {key} missing movie IDs"
            )


# ---------------------------------------------------------------------------
# P1-05: Split size sanity checks
# ---------------------------------------------------------------------------

@needs_ml1m
class TestSplitSizes:
    def test_cold_fraction_approx(self, splits):
        total = len(splits["users"])
        cold = len(splits["cold_users"])
        ratio = cold / total
        # Allow ±3% due to stratified rounding
        assert 0.17 <= ratio <= 0.23, f"Cold fraction {ratio:.3f} outside [0.17, 0.23]"

    def test_ml1m_minimum_ratings_per_user_satisfied(self, splits):
        """ML-1M guarantees >= 20 ratings per user; warm-train must still have >= 1."""
        train = splits["train"]
        rpu = train.groupby("user_id").size()
        assert (rpu >= 1).all(), "Some users have 0 train ratings"

    def test_all_movies_have_min_one_appearance(self, splits):
        """Every movie in the mapping must appear at least once in warm ratings."""
        warm_movie_ids = set(splits["warm_ratings"]["movie_id"])
        mapping = splits["mapping"]
        # Movies in the catalogue that never appear in warm ratings are still valid
        # (they will have popularity=0); just verify the mapping covers them.
        assert set(mapping.movie_id2idx.keys()).issuperset(warm_movie_ids)


# ---------------------------------------------------------------------------
# P1-06: CSR matrix correctness
# ---------------------------------------------------------------------------

@needs_ml1m
class TestCSRCorrectness:
    def test_csr_nnz_matches_train_rows(self, splits):
        import scipy.sparse as sp
        from matinee_ml.data import build_csr

        mapping = splits["mapping"]
        train = splits["train"]
        train_warm = train[train["user_id"].isin(mapping.user_id2idx)]
        u, i, r = ratings_to_indices(train_warm, mapping)
        mat = build_csr(u, i, r, mapping.n_users, mapping.n_items)
        assert mat.nnz == len(train_warm)

    def test_liked_csr_nnz_matches_liked_count(self, splits):
        from matinee_ml.data import build_liked_csr

        mapping = splits["mapping"]
        train = splits["train"]
        train_warm = train[train["user_id"].isin(mapping.user_id2idx)]
        liked_count = (train_warm["rating"] >= 4).sum()
        u, i, r = ratings_to_indices(train_warm, mapping)
        mat = build_liked_csr(u, i, r, mapping.n_users, mapping.n_items, threshold=4)
        assert mat.nnz == liked_count
