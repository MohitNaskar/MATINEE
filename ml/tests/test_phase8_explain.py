"""Phase 8: explanation layer tests.

TestEvidence          — build_evidence with mock data
TestTemplates         — generate_reason for each dominant_signal case
TestScorePercentiles  — monotonicity, range
TestLLMRewriter       — valid output, hallucinated film, over-length, timeout, cache
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import build_id_mapping
from matinee_ml.explain import (
    Evidence,
    LLMRewriter,
    build_evidence,
    generate_reason,
    scores_to_percentiles,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

N_ITEMS = 6
D = 32
SEED = 42


@pytest.fixture(scope="module")
def rng():
    return np.random.default_rng(SEED)


@pytest.fixture(scope="module")
def tiny_mapping():
    users = pd.DataFrame({
        "user_id": [1, 2],
        "gender": ["M", "F"],
        "age": [25, 35],
        "age_group": ["25-34", "35-44"],
        "occupation": [4, 1],
    })
    movies = pd.DataFrame({
        "movie_id": list(range(10, 10 + N_ITEMS * 10, 10)),   # 10,20,…,60
        "title": ["Alien (1979)", "The Thing (1982)", "Blade Runner (1982)",
                  "RoboCop (1987)", "Contact (1997)", "Event Horizon (1997)"],
        "year": [1979, 1982, 1982, 1987, 1997, 1997],
        "genres": [
            ["Sci-Fi", "Horror"],
            ["Sci-Fi", "Horror"],
            ["Sci-Fi", "Thriller"],
            ["Sci-Fi", "Action"],
            ["Sci-Fi", "Drama"],
            ["Sci-Fi", "Horror"],
        ],
    })
    return build_id_mapping(users, movies)


@pytest.fixture(scope="module")
def embeddings(rng):
    raw = rng.standard_normal((N_ITEMS, D)).astype(np.float32)
    norms = np.linalg.norm(raw, axis=1, keepdims=True)
    return raw / norms


@pytest.fixture(scope="module")
def movies_df():
    return pd.DataFrame({
        "movie_id": list(range(10, 10 + N_ITEMS * 10, 10)),
        "title": ["Alien (1979)", "The Thing (1982)", "Blade Runner (1982)",
                  "RoboCop (1987)", "Contact (1997)", "Event Horizon (1997)"],
        "year": [1979, 1982, 1982, 1987, 1997, 1997],
        "genres": [
            ["Sci-Fi", "Horror"],
            ["Sci-Fi", "Horror"],
            ["Sci-Fi", "Thriller"],
            ["Sci-Fi", "Action"],
            ["Sci-Fi", "Drama"],
            ["Sci-Fi", "Horror"],
        ],
    })


# ---------------------------------------------------------------------------
# TestEvidence
# ---------------------------------------------------------------------------

class TestEvidence:
    def test_basic_fields_populated(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(
            rec_item_idx=1,          # "The Thing"
            als_score=0.8,
            content_score=0.7,
            score_percentile=90,
            movies_df=movies_df,
            mapping=tiny_mapping,
            seed_item_indices=[0],   # "Alien" is seed
            embeddings=embeddings,
        )
        assert ev.recommended_movie == "The Thing (1982)"
        assert ev.score_percentile == 90
        assert isinstance(ev.shared_genres, list)

    def test_dominant_signal_both(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(1, als_score=0.5, content_score=0.5, score_percentile=50,
                            movies_df=movies_df, mapping=tiny_mapping)
        assert ev.dominant_signal == "both"

    def test_dominant_signal_als_only(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(1, als_score=0.5, content_score=0.0, score_percentile=50,
                            movies_df=movies_df, mapping=tiny_mapping)
        assert ev.dominant_signal == "als"

    def test_dominant_signal_content_only(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(1, als_score=0.0, content_score=0.5, score_percentile=50,
                            movies_df=movies_df, mapping=tiny_mapping)
        assert ev.dominant_signal == "content"

    def test_dominant_signal_popularity(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(1, als_score=0.0, content_score=0.0, score_percentile=50,
                            movies_df=movies_df, mapping=tiny_mapping)
        assert ev.dominant_signal == "popularity"

    def test_anchor_found_when_seed_provided(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(
            rec_item_idx=1,
            als_score=0.5, content_score=0.5, score_percentile=80,
            movies_df=movies_df, mapping=tiny_mapping,
            seed_item_indices=[0],
            embeddings=embeddings,
        )
        assert ev.anchor_movie != ""
        assert ev.anchor_movie_id is not None

    def test_no_anchor_without_seeds(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(
            rec_item_idx=1,
            als_score=0.5, content_score=0.5, score_percentile=80,
            movies_df=movies_df, mapping=tiny_mapping,
            seed_item_indices=None,
            embeddings=None,
        )
        assert ev.anchor_movie == ""
        assert ev.anchor_movie_id is None

    def test_shared_genres_subset_of_rec_genres(self, tiny_mapping, movies_df, embeddings):
        ev = build_evidence(
            rec_item_idx=1,  # The Thing: Sci-Fi, Horror
            als_score=0.5, content_score=0.5, score_percentile=80,
            movies_df=movies_df, mapping=tiny_mapping,
            seed_item_indices=[0],  # Alien: Sci-Fi, Horror
            embeddings=embeddings,
        )
        rec_row = movies_df[movies_df["movie_id"] == tiny_mapping.idx2movie_id[1]].iloc[0]
        rec_genres = set(rec_row["genres"])
        for g in ev.shared_genres:
            assert g in rec_genres


# ---------------------------------------------------------------------------
# TestTemplates
# ---------------------------------------------------------------------------

class TestTemplates:
    def _ev(self, **kwargs) -> Evidence:
        defaults = dict(
            recommended_movie="The Thing (1982)", recommended_movie_id=1,
            dominant_signal="both", anchor_movie="", anchor_movie_id=None,
            shared_genres=[], similarity=0.0, score_percentile=80,
        )
        defaults.update(kwargs)
        return Evidence(**defaults)

    def test_anchor_with_shared_genres(self):
        ev = self._ev(anchor_movie="Alien (1979)", shared_genres=["Sci-Fi", "Horror"])
        reason = generate_reason(ev)
        assert "Alien" in reason
        assert "Sci-Fi" in reason or "Horror" in reason
        assert reason.endswith(".")

    def test_anchor_no_shared_genres(self):
        ev = self._ev(anchor_movie="Alien (1979)", shared_genres=[])
        reason = generate_reason(ev)
        assert "Alien" in reason
        assert reason.endswith(".")

    def test_no_anchor_content_signal_with_genres(self):
        ev = self._ev(dominant_signal="content", shared_genres=["Drama"])
        reason = generate_reason(ev)
        assert "Drama" in reason

    def test_no_anchor_als_signal(self):
        ev = self._ev(dominant_signal="als")
        reason = generate_reason(ev)
        assert len(reason) > 0
        assert reason.endswith(".")

    def test_popularity_fallback_with_genres(self):
        ev = self._ev(dominant_signal="popularity", shared_genres=["Horror"])
        reason = generate_reason(ev)
        assert "Horror" in reason

    def test_popularity_fallback_no_genres(self):
        ev = self._ev(dominant_signal="popularity", shared_genres=[])
        reason = generate_reason(ev)
        assert len(reason) > 0
        assert reason.endswith(".")

    def test_year_stripped_from_anchor(self):
        ev = self._ev(anchor_movie="Alien (1979)", shared_genres=["Sci-Fi"])
        reason = generate_reason(ev)
        assert "1979" not in reason

    def test_three_genres_formatted_correctly(self):
        ev = self._ev(anchor_movie="Alien", shared_genres=["Sci-Fi", "Horror", "Action"])
        reason = generate_reason(ev)
        assert "and" in reason


# ---------------------------------------------------------------------------
# TestScorePercentiles
# ---------------------------------------------------------------------------

class TestScorePercentiles:
    def test_output_shape(self):
        scores = np.array([0.1, 0.5, 0.9, 0.3])
        p = scores_to_percentiles(scores)
        assert p.shape == (4,)

    def test_output_dtype(self):
        p = scores_to_percentiles(np.array([1.0, 2.0, 3.0]))
        assert p.dtype == np.int32

    def test_monotonic(self):
        scores = np.array([0.1, 0.5, 0.9, 0.3, 0.7])
        p = scores_to_percentiles(scores)
        order = np.argsort(scores)
        for i in range(len(order) - 1):
            assert p[order[i]] <= p[order[i + 1]]

    def test_range_0_to_100(self):
        scores = np.random.default_rng(0).uniform(0, 1, 50).astype(np.float32)
        p = scores_to_percentiles(scores)
        assert p.min() >= 0
        assert p.max() <= 100

    def test_empty_array(self):
        p = scores_to_percentiles(np.empty(0))
        assert len(p) == 0

    def test_single_element(self):
        p = scores_to_percentiles(np.array([0.5]))
        assert len(p) == 1


# ---------------------------------------------------------------------------
# TestLLMRewriter
# ---------------------------------------------------------------------------

class TestLLMRewriter:
    def _make_ev(self) -> Evidence:
        return Evidence(
            recommended_movie="The Thing",
            recommended_movie_id=1,
            dominant_signal="content",
            anchor_movie="Alien",
            anchor_movie_id=0,
            shared_genres=["Sci-Fi", "Horror"],
            similarity=0.9,
            score_percentile=85,
        )

    def test_valid_llm_output_returned(self):
        def good_client(prompt: str) -> str:
            return "Because you loved Alien, The Thing delivers the same Sci-Fi horror."

        rewriter = LLMRewriter(good_client)
        ev = self._make_ev()
        result = rewriter.rewrite(generate_reason(ev), ev)
        assert "Alien" in result or "Thing" in result

    def test_over_length_falls_back_to_template(self):
        def long_client(prompt: str) -> str:
            return "x" * 200   # too long

        rewriter = LLMRewriter(long_client)
        ev = self._make_ev()
        template = generate_reason(ev)
        result = rewriter.rewrite(template, ev)
        assert result == template

    def test_hallucinated_film_falls_back(self):
        def hallucinator(prompt: str) -> str:
            return 'Because you liked "Predator" and "Total Recall", this fits.'

        rewriter = LLMRewriter(hallucinator)
        ev = self._make_ev()
        template = generate_reason(ev)
        result = rewriter.rewrite(template, ev)
        assert result == template   # "Predator" not in evidence

    def test_timeout_falls_back_to_template(self):
        def slow_client(prompt: str) -> str:
            time.sleep(10)   # much longer than timeout
            return "This will never arrive."

        rewriter = LLMRewriter(slow_client, timeout=0.2)
        ev = self._make_ev()
        template = generate_reason(ev)
        t0 = time.time()
        result = rewriter.rewrite(template, ev)
        elapsed = time.time() - t0
        assert result == template
        assert elapsed < 2.0   # should not wait 10 seconds

    def test_exception_in_client_falls_back(self):
        def failing_client(prompt: str) -> str:
            raise RuntimeError("API unavailable")

        rewriter = LLMRewriter(failing_client)
        ev = self._make_ev()
        template = generate_reason(ev)
        result = rewriter.rewrite(template, ev)
        assert result == template

    def test_result_cached_on_second_call(self):
        call_count = []

        def counting_client(prompt: str) -> str:
            call_count.append(1)
            return "Great Sci-Fi horror like Alien."

        rewriter = LLMRewriter(counting_client)
        ev = self._make_ev()
        template = generate_reason(ev)
        rewriter.rewrite(template, ev)
        rewriter.rewrite(template, ev)
        assert len(call_count) == 1   # second call served from cache

    def test_newline_in_response_rejected(self):
        def multiline_client(prompt: str) -> str:
            return "Line one.\nLine two."

        rewriter = LLMRewriter(multiline_client)
        ev = self._make_ev()
        template = generate_reason(ev)
        result = rewriter.rewrite(template, ev)
        assert result == template
