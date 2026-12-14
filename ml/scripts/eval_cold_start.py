"""Evaluate cold-start recommendations at multiple seed sizes.

Usage:
    python scripts/eval_cold_start.py

Output:
    Table printed to stdout (seed_size → NDCG@10, Recall@10, HitRate@10)
    data/processed/cold_start_results.parquet
"""
from __future__ import annotations

import sys
import os
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from matinee_ml.data import (
    IdMapping, load_ml1m, load_popularity,
    load_demographic_popularity,
)
from matinee_ml.models.als import ALSRanker
from matinee_ml.models.baselines import DemographicPopRanker
from matinee_ml.models.cold_start import ColdStartRanker, evaluate_cold_start
from matinee_ml.utils import get_logger, seed_everything

logger = get_logger("eval_cold_start")
PROCESSED = ML_ROOT / "data" / "processed"


def main() -> None:
    cfg_path = ML_ROOT / "configs" / "base.yaml"
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    seed = cfg.get("seed", 42)
    liked_threshold = cfg.get("liked_threshold", 4)
    alpha = float(cfg.get("als", {}).get("alpha", 40.0))
    reg = float(cfg.get("als", {}).get("regularization", 0.01))
    seed_everything(seed)

    logger.info("Loading data …")
    mapping = IdMapping.load(PROCESSED / "id_mapping.json")
    cold_ratings = pd.read_parquet(PROCESSED / "cold_ratings.parquet")
    cold_users = pd.read_parquet(PROCESSED / "cold_users.parquet")
    pop_counts = load_popularity(PROCESSED / "popularity.json")
    demo_pop = load_demographic_popularity(PROCESSED / "demographic_popularity.json")

    users, movies, _ = load_ml1m()
    warm_users = users[~users["user_id"].isin(cold_users["user_id"])].copy()

    logger.info("Building DemographicPopRanker (fallback for 0-seed users) …")
    demo_ranker = DemographicPopRanker.from_data(pop_counts, demo_pop, warm_users, mapping)

    logger.info("Loading ALS factors …")
    als_data = np.load(PROCESSED / "als_factors.npz")
    als = ALSRanker(als_data["user_factors"], als_data["item_factors"])

    logger.info("Building ColdStartRanker …")
    cold_ranker = ColdStartRanker.from_als(als, demo_ranker, mapping, alpha=alpha, regularization=reg)

    seed_sizes = [0, 1, 3, 5, 10, 20]
    logger.info("Evaluating cold-start at seed sizes %s …", seed_sizes)
    result = evaluate_cold_start(
        cold_start_ranker=cold_ranker,
        cold_ratings=cold_ratings,
        cold_users=cold_users,
        mapping=mapping,
        seed_sizes=seed_sizes,
        liked_threshold=liked_threshold,
    )
    result.print_table()

    # Save summary
    rows = [
        {
            "seed_size": s,
            "ndcg@10": result.ndcg_at_10[s],
            "recall@10": result.recall_at_10[s],
            "hit_rate@10": result.hit_rate_at_10[s],
        }
        for s in seed_sizes
    ]
    out_path = PROCESSED / "cold_start_results.parquet"
    pd.DataFrame(rows).to_parquet(out_path, index=False)
    logger.info("Saved → %s", out_path)


if __name__ == "__main__":
    main()
