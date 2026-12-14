"""Phase 4: candidate generation tests (ALS, content index, union).

Tests:
  TestALSRanker          — Ranker protocol, shape/range on tiny data
  TestContentIndex       — FAISS vs brute-force parity, save/load round-trip
  TestContentRanker      — Ranker protocol, profile normalisation, shape/range
  TestCandidateUnion     — union ≥ each source recall, no-duplicate contract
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
from matinee_ml.models import Ranker
from matinee_ml.models.candidate_union import (
    CandidateUnion,
    evaluate_candidate_recall,
    recall_at_k_candidates,
)
from matinee_ml.models.content import ContentIndex, ContentRanker

# ---------------------------------------------------------------------------
# Shared tiny fixture (5 users, 8 items, random embeddings)
# ---------------------------------------------------------------------------

N_USERS = 5
N_ITEMS = 8
DIM = 32
SEED = 0


@pytest.fixture(scope="module")
def rng():
    return np.random.default_rng(SEED)


@pytest.fixture(scope="module")
def random_unit_embs(rng):
    """(N_ITEMS, DIM) L2-normalised float32 embeddings."""
    e = rng.standard_normal((N_ITEMS, DIM)).astype(np.float32)
    e /= np.linalg.norm(e, axis=1, keepdims=True)
    return e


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
        "genres": [["Action"], ["Drama"], ["Comedy"], ["Sci-Fi"], ["Drama"], ["Action"], ["Comedy"], ["Sci-Fi"]],
    })
    rows = []
    ts = 1000
    for uid in range(1, N_USERS + 1):
        for mid in [10, 20, 30]:
            rows.append((uid, mid, 5 if mid < 30 else 2, ts))
            ts += 10
    for mid in [40, 50, 60]:
        rows.append((1, mid, 4, ts)); ts += 10
    rows.append((2, 70, 5, ts)); ts += 10
    rows.append((3, 80, 4, ts)); ts += 10

    ratings = pd.DataFrame(rows, columns=["user_id", "movie_id", "rating", "timestamp"])
    mapping = build_id_mapping(users, movies)
    u, i, r = ratings_to_indices(ratings, mapping)
    train_csr = csr_matrix(
        (r, (u, i)), shape=(mapping.n_users, mapping.n_items), dtype=np.float32
    )
    liked_csr = build_liked_csr(u, i, r, mapping.n_users, mapping.n_items, threshold=4)
    return dict(
        users=users, movies=movies, ratings=ratings,
        mapping=mapping, train_csr=train_csr, liked_csr=liked_csr,
    )


# ---------------------------------------------------------------------------
# TestALSRanker
# ---------------------------------------------------------------------------

class TestALSRanker:
    @pytest.fixture(scope="class")
    def ranker(self, tiny_data):
        from matinee_ml.models.als import ALSRanker
        return ALSRanker.fit(
            tiny_data["train_csr"],
            factors=8, regularization=0.01, iterations=5, alpha=10.0, seed=42,
        )

    def test_satisfies_protocol(self, ranker):
        assert isinstance(ranker, Ranker)

    def test_score_shape(self, ranker):
        s = ranker.score_all(0)
        assert s.shape == (N_ITEMS,), f"Expected ({N_ITEMS},), got {s.shape}"

    def test_scores_are_finite(self, ranker):
        for u in range(N_USERS):
            assert np.all(np.isfinite(ranker.score_all(u))), f"Non-finite scores for user {u}"

    def test_different_users_different_scores(self, ranker):
        s0 = ranker.score_all(0)
        s1 = ranker.score_all(1)
        # With overwhelming probability ALS gives different scores for different users
        assert not np.allclose(s0, s1)

    def test_dimensions(self, ranker, tiny_data):
        assert ranker.n_users == tiny_data["mapping"].n_users
        assert ranker.n_items == tiny_data["mapping"].n_items
        assert ranker.n_factors == 8

    def test_user_factors_shape(self, ranker):
        assert ranker._uf.shape == (N_USERS, 8)

    def test_item_factors_shape(self, ranker):
        assert ranker._if.shape == (N_ITEMS, 8)


# ---------------------------------------------------------------------------
# TestContentIndex
# ---------------------------------------------------------------------------

class TestContentIndex:
    @pytest.fixture(scope="class")
    def index(self, random_unit_embs):
        item_ids = np.arange(N_ITEMS, dtype=np.int32)
        return ContentIndex(random_unit_embs, item_ids)

    def test_n_items(self, index):
        assert index.n_items == N_ITEMS

    def test_dim(self, index):
        assert index.dim == DIM

    def test_query_shape(self, index, random_unit_embs):
        q = random_unit_embs[:3]
        scores, items = index.query(q, k=5)
        assert scores.shape == (3, 5)
        assert items.shape == (3, 5)

    def test_faiss_vs_brute_force_parity(self, index, random_unit_embs):
        """FAISS top-k must match brute-force top-k exactly (IndexFlatIP is exact).

        k must be ≤ n_items to avoid FAISS padding duplicates.
        """
        k = min(6, N_ITEMS)
        q = random_unit_embs[:5]
        faiss_scores, faiss_items = index.query(q, k=k)
        bf_scores, bf_items = index.brute_force_query(q, k=k)
        np.testing.assert_array_equal(faiss_items, bf_items)
        np.testing.assert_allclose(faiss_scores, bf_scores, atol=1e-5)

    def test_query_returns_valid_item_ids(self, index, random_unit_embs):
        _, items = index.query(random_unit_embs[:2], k=N_ITEMS)
        assert np.all(items >= 0) and np.all(items < N_ITEMS)

    def test_scores_are_cosine_similarities(self, index, random_unit_embs):
        # For unit-norm vectors, inner product == cosine; should be in [-1, 1]
        q = random_unit_embs[:3]
        scores, _ = index.query(q, k=5)
        assert np.all(scores >= -1.01) and np.all(scores <= 1.01)

    def test_self_query_top1_is_self(self, index, random_unit_embs):
        """Each item's most similar item should be itself."""
        scores, items = index.query(random_unit_embs, k=1)
        expected = np.arange(N_ITEMS, dtype=np.int32)
        np.testing.assert_array_equal(items[:, 0], expected)

    def test_save_and_load_roundtrip(self, index, random_unit_embs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.faiss"
            index.save(path)
            loaded = ContentIndex.load(path)
        # Verify queries match
        q = random_unit_embs[:3]
        s1, i1 = index.query(q, k=5)
        s2, i2 = loaded.query(q, k=5)
        np.testing.assert_array_equal(i1, i2)
        np.testing.assert_allclose(s1, s2, atol=1e-5)

    def test_load_preserves_embeddings(self, index, random_unit_embs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.faiss"
            index.save(path)
            loaded = ContentIndex.load(path)
        np.testing.assert_allclose(index._embeddings, loaded._embeddings, atol=1e-6)


# ---------------------------------------------------------------------------
# TestContentRanker
# ---------------------------------------------------------------------------

class TestContentRanker:
    @pytest.fixture(scope="class")
    def ranker(self, tiny_data, random_unit_embs):
        return ContentRanker.from_data(
            random_unit_embs,
            tiny_data["ratings"],
            tiny_data["mapping"],
            liked_threshold=4,
        )

    def test_satisfies_protocol(self, ranker):
        assert isinstance(ranker, Ranker)

    def test_score_shape(self, ranker):
        s = ranker.score_all(0)
        assert s.shape == (N_ITEMS,)

    def test_scores_in_cosine_range(self, ranker):
        # Both embeddings and profiles are L2-normalised → score ∈ [-1, 1]
        for u in range(N_USERS):
            s = ranker.score_all(u)
            assert np.all(s >= -1.01) and np.all(s <= 1.01), \
                f"User {u}: scores out of [-1,1]: min={s.min():.3f} max={s.max():.3f}"

    def test_scores_are_finite(self, ranker):
        for u in range(N_USERS):
            assert np.all(np.isfinite(ranker.score_all(u)))

    def test_user_profiles_are_unit_norm(self, ranker):
        # Profiles for active users should be ~unit-norm after L2-normalisation
        norms = np.linalg.norm(ranker._profiles, axis=1)
        active = norms > 1e-6
        if active.any():
            np.testing.assert_allclose(norms[active], 1.0, atol=1e-5)

    def test_user_with_no_likes_gets_zero_scores(self, random_unit_embs, tiny_data):
        """A user with no liked films should get all-zero scores."""
        mapping = tiny_data["mapping"]
        # Build a ranker from empty ratings (no liked rows)
        empty_ratings = pd.DataFrame(columns=["user_id", "movie_id", "rating", "timestamp"])
        ranker = ContentRanker.from_data(
            random_unit_embs, empty_ratings, mapping, liked_threshold=4
        )
        for u in range(mapping.n_users):
            np.testing.assert_array_equal(ranker.score_all(u), np.zeros(N_ITEMS))


# ---------------------------------------------------------------------------
# TestCandidateUnion
# ---------------------------------------------------------------------------

class TestRecallHelpers:
    def test_perfect_recall(self):
        candidates = np.array([0, 1, 2])
        relevant = {0, 1, 2}
        assert recall_at_k_candidates(candidates, relevant) == 1.0

    def test_zero_recall(self):
        candidates = np.array([0, 1])
        relevant = {5, 6}
        assert recall_at_k_candidates(candidates, relevant) == 0.0

    def test_partial_recall(self):
        candidates = np.array([0, 1, 2, 3])
        relevant = {0, 5}
        assert recall_at_k_candidates(candidates, relevant) == pytest.approx(0.5)

    def test_empty_relevant_returns_zero(self):
        assert recall_at_k_candidates(np.array([0, 1]), set()) == 0.0


class TestCandidateUnion:
    @pytest.fixture(scope="class")
    def als_ranker(self, tiny_data):
        from matinee_ml.models.als import ALSRanker
        return ALSRanker.fit(
            tiny_data["train_csr"],
            factors=8, regularization=0.01, iterations=5, alpha=10.0, seed=42,
        )

    @pytest.fixture(scope="class")
    def content_ranker(self, tiny_data, random_unit_embs):
        return ContentRanker.from_data(
            random_unit_embs, tiny_data["ratings"], tiny_data["mapping"], liked_threshold=4
        )

    @pytest.fixture(scope="class")
    def union(self, als_ranker, content_ranker):
        return CandidateUnion({"als": als_ranker, "content": content_ranker})

    def test_candidates_no_duplicates(self, union):
        cands = union.candidates_for_user(0, exclude=set(), k=N_ITEMS)
        assert len(cands) == len(set(cands.tolist())), "Duplicate candidates in union"

    def test_candidates_exclude_train_items(self, union, tiny_data):
        exclude = {0, 1, 2}
        cands = union.candidates_for_user(0, exclude=exclude, k=N_ITEMS)
        for c in cands:
            assert c not in exclude, f"Excluded item {c} appeared in candidates"

    def test_union_recall_ge_als_recall(self, tiny_data, als_ranker, content_ranker):
        """Union recall@k ≥ ALS recall@k for all users (union is a superset)."""
        mapping = tiny_data["mapping"]
        train_df = tiny_data["ratings"]
        # Use all ratings as val (self-recall test; just checks monotonicity)
        result = evaluate_candidate_recall(
            rankers={"als": als_ranker, "content": content_ranker},
            train_df=pd.DataFrame(columns=["user_id", "movie_id", "rating"]),
            target_df=train_df,
            mapping=mapping,
            k_list=[4, 8],
            liked_threshold=4,
        )
        for k in [4, 8]:
            als_r = result.source_recalls["als"][k]
            union_r = result.union_recalls[k]
            assert union_r >= als_r - 1e-9, \
                f"Union recall@{k} ({union_r:.4f}) < ALS recall ({als_r:.4f})"

    def test_union_recall_ge_content_recall(self, tiny_data, als_ranker, content_ranker):
        """Union recall@k ≥ content recall@k."""
        mapping = tiny_data["mapping"]
        result = evaluate_candidate_recall(
            rankers={"als": als_ranker, "content": content_ranker},
            train_df=pd.DataFrame(columns=["user_id", "movie_id", "rating"]),
            target_df=tiny_data["ratings"],
            mapping=mapping,
            k_list=[4, 8],
            liked_threshold=4,
        )
        for k in [4, 8]:
            content_r = result.source_recalls["content"][k]
            union_r = result.union_recalls[k]
            assert union_r >= content_r - 1e-9, \
                f"Union recall@{k} ({union_r:.4f}) < content recall ({content_r:.4f})"

    def test_source_names(self, union):
        assert set(union.source_names) == {"als", "content"}
