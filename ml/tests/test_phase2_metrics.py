"""Phase 2 metric unit tests — all expected values computed by hand.

Setup for most tests:
    Items 0–4 (5 items total).
    Scores: item 0 = 5.0, 1 = 4.0, 2 = 3.0, 3 = 2.0, 4 = 1.0
    Train items (excluded): {3, 4}
    After exclusion + sort: [0, 1, 2]
    Relevant (liked): {0, 2}

Manual computations (k=3 unless stated):
    DCG   = 1/log2(2) + 0/log2(3) + 1/log2(4) = 1.0 + 0 + 0.5 = 1.5
    IDCG  = 1/log2(2) + 1/log2(3)             = 1.0 + 0.63093 = 1.63093
    NDCG  = 1.5 / 1.63093                     ≈ 0.91970
    Recall = 2/2                               = 1.0
    HitRate = 1                                = 1.0
    AP    = (P@1 + P@3) / min(2,3)
          = (1/1 + 2/3) / 2                   = (1 + 0.66667) / 2 = 0.83333
    CovK  = 3/5 (items 0,1,2 seen)            = 0.6

    NDCG@1: ranked=[0], rel={0,2}
        DCG=1/log2(2)=1.0, IDCG=1/log2(2)=1.0 → 1.0
    NDCG@2: ranked=[0,1], rel={0,2}
        DCG=1/log2(2)+0/log2(3)=1.0, IDCG=1.63093 → 0.61314
    Recall@1 = 1/2 = 0.5
    HitRate@1 = 1.0 (item 0 is relevant)
    AP@1: (P@1) / min(2,1) = 1/1 / 1 = 1.0
    AP@2: only item 0 is relevant in top-2
          (P@1) / min(2,2) = (1/1) / 2 = 0.5

    Graded NDCG (ratings: item0=5→gain2, item2=4→gain1):
        ranked=[0,1,2], relevance={0:2, 2:1}
        gDCG   = 2/log2(2) + 0 + 1/log2(4) = 2.0 + 0.5 = 2.5
        gIDCG  = 2/log2(2) + 1/log2(3)     = 2.0 + 0.63093 = 2.63093
        gNDCG  = 2.5 / 2.63093             ≈ 0.95026

    Avg popularity (pop=[10,20,30,40,50], ranked=[0,1,2]):
        avg = (10+20+30)/3 = 20.0
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from matinee_ml.metrics import (
    average_precision_at_k,
    catalogue_coverage_at_k,
    avg_popularity_at_k,
    dcg_at_k,
    dcg_graded_at_k,
    hit_rate_at_k,
    idcg_at_k,
    idcg_graded_at_k,
    ndcg_at_k,
    ndcg_graded_at_k,
    recall_at_k,
    compute_metrics,
)
from matinee_ml.eval import rank_items, bootstrap_mean_ci

# Shared fixture items (after exclusion+sort)
RANKED_3 = [0, 1, 2]
RELEVANT = {0, 2}
N_ITEMS = 5


# ---------------------------------------------------------------------------
# DCG / IDCG helpers
# ---------------------------------------------------------------------------

class TestDCGHelpers:
    def test_dcg_all_relevant(self):
        # ranked=[0,1,2], all relevant → 1/log2(2) + 1/log2(3) + 1/log2(4)
        expected = 1.0 + 1 / math.log2(3) + 0.5
        assert dcg_at_k([0, 1, 2], {0, 1, 2}) == pytest.approx(expected, rel=1e-6)

    def test_dcg_no_relevant(self):
        assert dcg_at_k([0, 1, 2], set()) == pytest.approx(0.0)

    def test_dcg_partial(self):
        # items [0, 1, 2], relevant={0, 2}
        expected = 1.0 + 0.0 + 0.5  # 1.5
        assert dcg_at_k(RANKED_3, RELEVANT) == pytest.approx(1.5, rel=1e-9)

    def test_idcg_k_larger_than_relevant(self):
        # 2 relevant items, k=5 → IDCG = 1/log2(2) + 1/log2(3)
        expected = 1.0 + 1 / math.log2(3)
        assert idcg_at_k(2, 5) == pytest.approx(expected, rel=1e-6)

    def test_idcg_zero_relevant(self):
        assert idcg_at_k(0, 5) == pytest.approx(0.0)

    def test_idcg_k_one(self):
        assert idcg_at_k(3, 1) == pytest.approx(1.0)  # 1/log2(2)

    def test_idcg_graded(self):
        # gains {0: 2, 2: 1} → sorted [2, 1] → 2/log2(2) + 1/log2(3)
        relevance = {0: 2.0, 2: 1.0}
        expected = 2.0 + 1 / math.log2(3)
        assert idcg_graded_at_k(relevance, 3) == pytest.approx(expected, rel=1e-6)

    def test_dcg_graded(self):
        # ranked=[0,1,2], relevance={0:2, 2:1}
        # 2/log2(2) + 0 + 1/log2(4) = 2.0 + 0.5 = 2.5
        relevance = {0: 2.0, 2: 1.0}
        assert dcg_graded_at_k([0, 1, 2], relevance) == pytest.approx(2.5, rel=1e-9)


# ---------------------------------------------------------------------------
# NDCG (binary)
# ---------------------------------------------------------------------------

class TestNDCG:
    def test_ndcg_k3(self):
        # From manual computation above
        idcg = 1.0 + 1 / math.log2(3)
        expected = 1.5 / idcg
        assert ndcg_at_k(RANKED_3, RELEVANT) == pytest.approx(expected, rel=1e-6)

    def test_ndcg_k1_hit(self):
        assert ndcg_at_k([0], RELEVANT) == pytest.approx(1.0)

    def test_ndcg_k1_miss(self):
        # top-1 is irrelevant
        assert ndcg_at_k([1], RELEVANT) == pytest.approx(0.0)

    def test_ndcg_k2(self):
        # ranked=[0,1], relevant={0,2}
        # DCG = 1.0,  IDCG = 1.0 + 1/log2(3) ≈ 1.63093
        expected = 1.0 / (1.0 + 1 / math.log2(3))
        assert ndcg_at_k([0, 1], RELEVANT) == pytest.approx(expected, rel=1e-6)

    def test_ndcg_no_relevant(self):
        assert ndcg_at_k(RANKED_3, set()) == pytest.approx(0.0)

    def test_ndcg_perfect(self):
        # Rank the 2 relevant items first
        assert ndcg_at_k([0, 2], RELEVANT) == pytest.approx(1.0)

    def test_ndcg_one_relevant_in_set(self):
        # Only 1 item relevant; it's at rank 1
        assert ndcg_at_k([0], {0}) == pytest.approx(1.0)

    def test_ndcg_one_relevant_at_rank2(self):
        # 1 relevant item at rank 2 → DCG = 1/log2(3), IDCG = 1/log2(2) = 1.0
        expected = (1 / math.log2(3)) / 1.0
        assert ndcg_at_k([1, 0], {0}) == pytest.approx(expected, rel=1e-6)


# ---------------------------------------------------------------------------
# Graded NDCG
# ---------------------------------------------------------------------------

class TestNDCGGraded:
    def test_graded_ndcg_k3(self):
        # From manual computation: gNDCG ≈ 0.95026
        relevance = {0: 2.0, 2: 1.0}
        g_idcg = 2.0 + 1 / math.log2(3)
        expected = 2.5 / g_idcg
        assert ndcg_graded_at_k([0, 1, 2], relevance) == pytest.approx(expected, rel=1e-6)

    def test_graded_equal_to_binary_when_uniform_gains(self):
        # If all gains are 1.0, graded NDCG should equal binary NDCG
        relevance = {0: 1.0, 2: 1.0}
        binary = ndcg_at_k(RANKED_3, RELEVANT)
        graded = ndcg_graded_at_k(RANKED_3, relevance)
        assert graded == pytest.approx(binary, rel=1e-6)

    def test_graded_ndcg_no_relevant(self):
        assert ndcg_graded_at_k(RANKED_3, {}) == pytest.approx(0.0)

    def test_graded_ndcg_all_zero_gains(self):
        assert ndcg_graded_at_k(RANKED_3, {0: 0.0, 1: 0.0}) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Recall
# ---------------------------------------------------------------------------

class TestRecall:
    def test_recall_k3_full(self):
        # Both relevant items in top-3 → 1.0
        assert recall_at_k(RANKED_3, RELEVANT) == pytest.approx(1.0)

    def test_recall_k1(self):
        # Only item 0 in top-1; 2 relevant total → 0.5
        assert recall_at_k([0], RELEVANT) == pytest.approx(0.5)

    def test_recall_k1_miss(self):
        assert recall_at_k([1], RELEVANT) == pytest.approx(0.0)

    def test_recall_no_relevant(self):
        assert recall_at_k(RANKED_3, set()) == pytest.approx(0.0)

    def test_recall_all_items_relevant(self):
        assert recall_at_k([0, 1, 2], {0, 1, 2}) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# HitRate
# ---------------------------------------------------------------------------

class TestHitRate:
    def test_hit_k3(self):
        assert hit_rate_at_k(RANKED_3, RELEVANT) == pytest.approx(1.0)

    def test_hit_k1_hit(self):
        assert hit_rate_at_k([0], RELEVANT) == pytest.approx(1.0)

    def test_hit_k1_miss(self):
        assert hit_rate_at_k([1], RELEVANT) == pytest.approx(0.0)

    def test_hit_no_relevant(self):
        assert hit_rate_at_k(RANKED_3, set()) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Average Precision (MAP input)
# ---------------------------------------------------------------------------

class TestAveragePrecision:
    def test_ap_k3(self):
        # (P@1 + P@3) / min(2, 3) = (1 + 2/3) / 2 = 5/6
        expected = (1.0 + 2 / 3) / 2
        assert average_precision_at_k(RANKED_3, RELEVANT) == pytest.approx(expected, rel=1e-6)

    def test_ap_k1_hit(self):
        # P@1 = 1, denom = min(2,1) = 1 → 1.0
        assert average_precision_at_k([0], RELEVANT) == pytest.approx(1.0)

    def test_ap_k1_miss(self):
        assert average_precision_at_k([1], RELEVANT) == pytest.approx(0.0)

    def test_ap_k2(self):
        # ranked=[0,1], only item 0 relevant in top-2
        # (P@1) / min(2,2) = (1/1) / 2 = 0.5
        assert average_precision_at_k([0, 1], RELEVANT) == pytest.approx(0.5)

    def test_ap_perfect_k2(self):
        # ranked=[0,2], both relevant → (1 + 2/2) / 2 = 1.0
        assert average_precision_at_k([0, 2], RELEVANT) == pytest.approx(1.0)

    def test_ap_no_relevant(self):
        assert average_precision_at_k(RANKED_3, set()) == pytest.approx(0.0)

    def test_ap_reversed_order(self):
        # Relevant items in reversed order: [2, 1, 0] with relevant={0,2}
        # rank 0: item 2 → relevant → P@1=1
        # rank 1: item 1 → not relevant
        # rank 2: item 0 → relevant → P@3=2/3
        # AP = (1 + 2/3) / 2 = 5/6  — same score, different position (symmetric by DCG)
        # But AP is NOT symmetric: depends on position
        # Actually: AP = (P@1 + P@3) / min(2,3) = (1 + 2/3) / 2 = 5/6
        expected = (1.0 + 2 / 3) / 2
        assert average_precision_at_k([2, 1, 0], RELEVANT) == pytest.approx(expected, rel=1e-6)


# ---------------------------------------------------------------------------
# Catalogue coverage
# ---------------------------------------------------------------------------

class TestCatalogueCoverage:
    def test_coverage_all_same(self):
        # 3 users, all recommend {0, 1, 2}
        recs = [np.array([0, 1, 2])] * 3
        assert catalogue_coverage_at_k(recs, N_ITEMS) == pytest.approx(3 / 5)

    def test_coverage_disjoint(self):
        # User 1 → {0,1}, user 2 → {2,3}, user 3 → {4}
        recs = [np.array([0, 1]), np.array([2, 3]), np.array([4])]
        assert catalogue_coverage_at_k(recs, N_ITEMS) == pytest.approx(1.0)

    def test_coverage_empty(self):
        assert catalogue_coverage_at_k([], N_ITEMS) == pytest.approx(0.0)

    def test_coverage_zero_items(self):
        assert catalogue_coverage_at_k([np.array([0, 1])], 0) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# Average popularity (novelty proxy)
# ---------------------------------------------------------------------------

class TestAvgPopularity:
    def test_avg_pop(self):
        pop = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        assert avg_popularity_at_k([0, 1, 2], pop) == pytest.approx(20.0)

    def test_avg_pop_empty(self):
        pop = np.array([10.0, 20.0, 30.0])
        assert avg_popularity_at_k([], pop) == pytest.approx(0.0)

    def test_avg_pop_dict(self):
        pop_dict = {0: 10, 1: 20, 2: 30}
        assert avg_popularity_at_k([0, 1, 2], pop_dict) == pytest.approx(20.0)

    def test_avg_pop_missing_items(self):
        # Item 99 not in dict → treated as 0
        pop_dict = {0: 10}
        assert avg_popularity_at_k([0, 99], pop_dict) == pytest.approx(5.0)


# ---------------------------------------------------------------------------
# rank_items (eval harness utility)
# ---------------------------------------------------------------------------

class TestRankItems:
    def test_basic_ranking(self):
        scores = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
        ranked = rank_items(scores, {3, 4}, k=3)
        np.testing.assert_array_equal(ranked, [0, 1, 2])

    def test_excludes_all_top(self):
        scores = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
        # Exclude items 0 and 1 (highest scored)
        ranked = rank_items(scores, {0, 1}, k=2)
        np.testing.assert_array_equal(ranked, [2, 3])

    def test_k_larger_than_available(self):
        # Only 3 items after exclusion; k=10 should return all 3
        scores = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
        ranked = rank_items(scores, {3, 4}, k=10)
        assert len(ranked) == 3

    def test_all_excluded(self):
        scores = np.array([5.0, 4.0, 3.0])
        ranked = rank_items(scores, {0, 1, 2}, k=5)
        assert len(ranked) == 0

    def test_deterministic_tie_breaking(self):
        # Equal scores: whichever index numpy picks, it must be deterministic
        scores = np.array([1.0, 1.0, 1.0])
        r1 = rank_items(scores, set(), k=3)
        r2 = rank_items(scores, set(), k=3)
        np.testing.assert_array_equal(r1, r2)


# ---------------------------------------------------------------------------
# Bootstrap CI
# ---------------------------------------------------------------------------

class TestBootstrapCI:
    def test_mean_matches(self):
        values = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
        mean, lo, hi = bootstrap_mean_ci(values, n_bootstrap=200, seed=42)
        assert mean == pytest.approx(values.mean(), rel=1e-9)

    def test_ci_contains_mean(self):
        values = np.array([0.1, 0.3, 0.5, 0.7, 0.9])
        mean, lo, hi = bootstrap_mean_ci(values, n_bootstrap=200, seed=42)
        assert lo <= mean <= hi

    def test_empty_values(self):
        mean, lo, hi = bootstrap_mean_ci(np.array([]), seed=42)
        assert mean == pytest.approx(0.0)
        assert lo == pytest.approx(0.0)
        assert hi == pytest.approx(0.0)

    def test_constant_values(self):
        # Constant array: mean = value, CI = [value, value]
        values = np.full(10, 0.42)
        mean, lo, hi = bootstrap_mean_ci(values, n_bootstrap=100, seed=0)
        assert mean == pytest.approx(0.42)
        assert lo == pytest.approx(0.42, abs=1e-9)
        assert hi == pytest.approx(0.42, abs=1e-9)

    def test_ci_width_decreases_with_more_samples(self):
        rng = np.random.default_rng(42)
        small = rng.uniform(size=10)
        large = rng.uniform(size=1000)
        _, lo_s, hi_s = bootstrap_mean_ci(small, n_bootstrap=500, seed=42)
        _, lo_l, hi_l = bootstrap_mean_ci(large, n_bootstrap=500, seed=42)
        assert (hi_s - lo_s) > (hi_l - lo_l)


# ---------------------------------------------------------------------------
# compute_metrics convenience wrapper
# ---------------------------------------------------------------------------

class TestComputeMetrics:
    def test_all_keys_present(self):
        m = compute_metrics(
            ranked_k=np.array(RANKED_3),
            relevant=RELEVANT,
            relevance_graded={0: 2.0, 2: 1.0},
            pop_counts=np.array([10.0, 20.0, 30.0, 40.0, 50.0]),
        )
        for key in ("ndcg", "recall", "hit_rate", "map", "ndcg_graded", "avg_pop"):
            assert key in m

    def test_values_in_range(self):
        m = compute_metrics(
            ranked_k=np.array(RANKED_3),
            relevant=RELEVANT,
            relevance_graded={0: 2.0, 2: 1.0},
        )
        for key in ("ndcg", "recall", "hit_rate", "map", "ndcg_graded"):
            assert 0.0 <= m[key] <= 1.0, f"{key} = {m[key]} out of [0,1]"
