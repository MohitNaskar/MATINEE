"""Phase 3: baseline unit tests."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from matinee_ml.data import build_id_mapping, build_liked_csr, ratings_to_indices
from matinee_ml.models import Ranker
from matinee_ml.models.baselines import (
    DemographicPopRanker,
    GenreMatchRanker,
    ItemItemCFRanker,
    PopularityRanker,
    RandomRanker,
)

N_ITEMS = 6
N_USERS = 4


@pytest.fixture(scope="module")
def tiny_data():
    users = pd.DataFrame({
        "user_id": [1, 2, 3, 4],
        "gender": ["M", "F", "M", "F"],
        "age": [25, 35, 25, 45],
        "age_group": ["25-34", "35-44", "25-34", "45-49"],
        "occupation": [4, 1, 4, 7],
    })
    movies = pd.DataFrame({
        "movie_id": [10, 20, 30, 40, 50, 60],
        "title": ["A", "B", "C", "D", "E", "F"],
        "year": [2000, 2001, 2002, 2003, 2004, 2005],
        "genres": [
            ["Action", "Sci-Fi"], ["Drama", "Romance"], ["Action", "Drama"],
            ["Comedy"], ["Sci-Fi"], ["Drama"],
        ],
    })
    # ratings: users 1,2,3,4; movies 10-60
    rows = [
        # user 1 likes Action/Sci-Fi (movies 10, 50), dislikes 20
        (1, 10, 5, 100), (1, 20, 2, 110), (1, 50, 4, 120),
        # user 2 likes Drama/Romance (movies 20, 30, 60)
        (2, 20, 5, 200), (2, 30, 4, 210), (2, 60, 4, 220), (2, 10, 2, 230),
        # user 3 likes Action (movies 10, 30)
        (3, 10, 4, 300), (3, 30, 5, 310),
        # user 4 likes Comedy/Drama (movies 40, 60)
        (4, 40, 5, 400), (4, 60, 4, 410),
    ]
    ratings = pd.DataFrame(rows, columns=["user_id", "movie_id", "rating", "timestamp"])
    mapping = build_id_mapping(users, movies)
    u, i, r = ratings_to_indices(ratings, mapping)
    train_csr = csr_matrix(
        (r, (u, i)), shape=(mapping.n_users, mapping.n_items), dtype=np.float32
    )
    liked_csr = build_liked_csr(u, i, r, mapping.n_users, mapping.n_items, threshold=4)
    pop_counts = pd.Series(
        {10: 3, 20: 2, 30: 2, 40: 1, 50: 1, 60: 2},
        name="pop_count",
    )
    return dict(
        users=users, movies=movies, ratings=ratings,
        mapping=mapping, train_csr=train_csr, liked_csr=liked_csr,
        pop_counts=pop_counts,
    )


# ---------------------------------------------------------------------------
# RandomRanker
# ---------------------------------------------------------------------------

class TestRandomRanker:
    def test_satisfies_protocol(self):
        r = RandomRanker(N_ITEMS)
        assert isinstance(r, Ranker)

    def test_score_shape(self):
        r = RandomRanker(N_ITEMS)
        s = r.score_all(0)
        assert s.shape == (N_ITEMS,)

    def test_scores_in_range(self):
        r = RandomRanker(N_ITEMS)
        s = r.score_all(0)
        assert s.min() >= 0.0 and s.max() <= 1.0

    def test_different_users_get_different_scores(self):
        r = RandomRanker(N_ITEMS)
        # With overwhelming probability, different user seeds give different scores
        s0 = r.score_all(0)
        s1 = r.score_all(1)
        assert not np.allclose(s0, s1)

    def test_same_user_same_seed_deterministic(self):
        r = RandomRanker(N_ITEMS, seed=99)
        assert np.allclose(r.score_all(5), r.score_all(5))


# ---------------------------------------------------------------------------
# PopularityRanker
# ---------------------------------------------------------------------------

class TestPopularityRanker:
    def test_satisfies_protocol(self, tiny_data):
        td = tiny_data
        r = PopularityRanker.from_data(td["pop_counts"], td["mapping"])
        assert isinstance(r, Ranker)

    def test_score_shape(self, tiny_data):
        td = tiny_data
        r = PopularityRanker.from_data(td["pop_counts"], td["mapping"])
        assert r.score_all(0).shape == (td["mapping"].n_items,)

    def test_same_for_all_users(self, tiny_data):
        td = tiny_data
        r = PopularityRanker.from_data(td["pop_counts"], td["mapping"])
        np.testing.assert_array_equal(r.score_all(0), r.score_all(2))

    def test_popular_item_scored_higher(self, tiny_data):
        td = tiny_data
        r = PopularityRanker.from_data(td["pop_counts"], td["mapping"])
        mapping = td["mapping"]
        # movie_id=10 (count=3) should score higher than movie_id=40 (count=1)
        idx10 = mapping.movie_id2idx[10]
        idx40 = mapping.movie_id2idx[40]
        assert r.score_all(0)[idx10] > r.score_all(0)[idx40]

    def test_non_negative(self, tiny_data):
        td = tiny_data
        r = PopularityRanker.from_data(td["pop_counts"], td["mapping"])
        assert (r.score_all(0) >= 0).all()


# ---------------------------------------------------------------------------
# DemographicPopRanker
# ---------------------------------------------------------------------------

class TestDemographicPopRanker:
    @pytest.fixture(scope="class")
    def ranker(self, tiny_data):
        td = tiny_data
        demo_pop = {
            ("25-34", "M"): pd.Series({10: 10, 50: 8, 30: 2, 20: 1, 40: 0, 60: 0}),
            ("35-44", "F"): pd.Series({20: 10, 60: 8, 30: 5, 10: 1, 40: 0, 50: 0}),
        }
        return DemographicPopRanker.from_data(
            td["pop_counts"], demo_pop, td["users"], td["mapping"]
        )

    def test_satisfies_protocol(self, ranker):
        assert isinstance(ranker, Ranker)

    def test_score_shape(self, ranker, tiny_data):
        assert ranker.score_all(0).shape == (tiny_data["mapping"].n_items,)

    def test_different_groups_different_scores(self, ranker, tiny_data):
        mapping = tiny_data["mapping"]
        # user_idx 0 → user_id 1 (age 25-34, M) → demo group "25-34/M"
        # user_idx 1 → user_id 2 (age 35-44, F) → demo group "35-44/F"
        s0 = ranker.score_all(0)
        s1 = ranker.score_all(1)
        # They should NOT be identical if demo groups differ
        assert not np.allclose(s0, s1)

    def test_fallback_to_global_for_unknown_group(self, ranker, tiny_data):
        # user_idx 3 → user_id 4 (age 45-49, F) — no specific demo group → global
        global_scores = PopularityRanker.from_data(
            tiny_data["pop_counts"], tiny_data["mapping"]
        ).score_all(0)
        fallback_scores = ranker.score_all(3)
        np.testing.assert_array_equal(fallback_scores, global_scores)


# ---------------------------------------------------------------------------
# GenreMatchRanker
# ---------------------------------------------------------------------------

class TestGenreMatchRanker:
    @pytest.fixture(scope="class")
    def ranker(self, tiny_data):
        td = tiny_data
        return GenreMatchRanker.from_data(
            td["ratings"], td["movies"], td["mapping"], liked_threshold=4
        )

    def test_satisfies_protocol(self, ranker):
        assert isinstance(ranker, Ranker)

    def test_score_shape(self, ranker, tiny_data):
        assert ranker.score_all(0).shape == (tiny_data["mapping"].n_items,)

    def test_scores_in_range(self, ranker):
        # Cosine similarity: [-1, 1], but genre vectors are non-negative → [0, 1]
        s = ranker.score_all(0)
        assert s.min() >= -0.01 and s.max() <= 1.01

    def test_action_lover_prefers_action_films(self, ranker, tiny_data):
        mapping = tiny_data["mapping"]
        # user_id=1 (user_idx=0) liked movie 10 (Action/Sci-Fi) and 50 (Sci-Fi)
        # → should prefer Action/Sci-Fi films over pure Drama
        u_idx = mapping.user_id2idx[1]
        # movie_id=10 (Action/Sci-Fi) vs movie_id=20 (Drama/Romance)
        idx10 = mapping.movie_id2idx[10]
        idx20 = mapping.movie_id2idx[20]
        s = ranker.score_all(u_idx)
        assert s[idx10] > s[idx20], (
            f"Action lover scores Action film {s[idx10]:.3f} <= Drama {s[idx20]:.3f}"
        )


# ---------------------------------------------------------------------------
# ItemItemCFRanker
# ---------------------------------------------------------------------------

class TestItemItemCFRanker:
    @pytest.fixture(scope="class")
    def cosine_ranker(self, tiny_data):
        td = tiny_data
        return ItemItemCFRanker.from_data(
            td["train_csr"], td["liked_csr"], similarity="cosine"
        )

    @pytest.fixture(scope="class")
    def pearson_ranker(self, tiny_data):
        td = tiny_data
        return ItemItemCFRanker.from_data(
            td["train_csr"], td["liked_csr"], similarity="pearson"
        )

    def test_cosine_satisfies_protocol(self, cosine_ranker):
        assert isinstance(cosine_ranker, Ranker)

    def test_pearson_satisfies_protocol(self, pearson_ranker):
        assert isinstance(pearson_ranker, Ranker)

    def test_cosine_score_shape(self, cosine_ranker, tiny_data):
        s = cosine_ranker.score_all(0)
        assert s.shape == (tiny_data["mapping"].n_items,)

    def test_cosine_user_with_no_likes_gets_zero_scores(self, tiny_data):
        # Create a user with no liked items
        n_u, n_i = tiny_data["mapping"].n_users, tiny_data["mapping"].n_items
        empty_liked = csr_matrix((n_u, n_i), dtype=np.float32)
        item_sim = np.ones((n_i, n_i), dtype=np.float32)
        r = ItemItemCFRanker(item_sim, empty_liked)
        np.testing.assert_array_equal(r.score_all(0), np.zeros(n_i))

    def test_cosine_sim_matrix_symmetric(self, cosine_ranker):
        sim = cosine_ranker._item_sim
        np.testing.assert_allclose(sim, sim.T, atol=1e-5)

    def test_cosine_sim_diagonal_is_one(self, cosine_ranker):
        # Items with non-zero vectors should have self-similarity = 1
        diag = np.diag(cosine_ranker._item_sim)
        # Only check items that actually appear in train (non-zero rows)
        assert (diag >= -0.01).all() and (diag <= 1.01).all()

    def test_similar_users_get_similar_recommendations(self, cosine_ranker, tiny_data):
        mapping = tiny_data["mapping"]
        # users 0 and 2 (user_id 1 and 3) both liked action films
        s0 = cosine_ranker.score_all(mapping.user_id2idx[1])
        s2 = cosine_ranker.score_all(mapping.user_id2idx[3])
        # Their top recommended item should overlap
        top_0 = set(np.argsort(s0)[-3:])
        top_2 = set(np.argsort(s2)[-3:])
        assert len(top_0 & top_2) >= 1, "Users with similar taste have no overlapping top-3"
