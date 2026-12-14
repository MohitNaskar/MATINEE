"""Train the LightGBM LambdaRank reranker (Phase 5).

Usage:
    python scripts/train_reranker.py [--candidate-k 200] [--n-estimators 300]

Training protocol:
  - Candidates: union of ALS top-K + content top-K per warm user
  - Labels from warm_val (grade 2 = rating≥5, grade 1 = liked, 0 = not in val)
  - Fits LGBMRanker(objective='lambdarank')
  - Evaluates on warm_val (training labels — shows convergence)
  - Evaluates on warm_test (clean hold-out)

Outputs:
    data/processed/reranker.pkl
    data/processed/reranker_val_results.parquet
    MLflow run
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")

from matinee_ml.data import IdMapping, load_ml1m, load_popularity
from matinee_ml.eval import EvalResult, _git_commit, evaluate_recommender, log_to_mlflow
from matinee_ml.features import build_item_features, build_user_features
from matinee_ml.models.als import ALSRanker
from matinee_ml.models.content import ContentIndex, ContentRanker
from matinee_ml.models.reranker import LGBMReranker
from matinee_ml.utils import get_logger, seed_everything

logger = get_logger("train_reranker")
PROCESSED = ML_ROOT / "data" / "processed"


def _require_artifacts() -> None:
    missing = [
        p for p in [
            PROCESSED / "als_factors.npz",
            PROCESSED / "content_index.faiss",
            PROCESSED / "content_user_profiles.npy",
        ] if not p.exists()
    ]
    if missing:
        print("ERROR: Missing artifacts:", [str(m) for m in missing])
        print("Run:  python scripts/train.py --eval")
        print("      python scripts/build_index.py")
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train LightGBM LambdaRank reranker")
    parser.add_argument("--candidate-k", type=int, default=200, help="Candidates per source")
    parser.add_argument("--n-estimators", type=int, default=300)
    parser.add_argument("--num-leaves", type=int, default=63)
    parser.add_argument("--lr", type=float, default=0.05)
    parser.add_argument("--config", default=str(ML_ROOT / "configs" / "base.yaml"))
    args = parser.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    seed = cfg.get("seed", 42)
    liked_threshold = cfg.get("liked_threshold", 4)
    k_list: list[int] = cfg.get("eval", {}).get("top_k", [10, 50, 100])
    n_bootstrap: int = cfg.get("eval", {}).get("bootstrap_n", 200)
    tracking_uri = str(ML_ROOT / cfg.get("mlflow", {}).get("tracking_uri", "mlruns"))
    experiment_name = cfg.get("mlflow", {}).get("experiment_name", "matinee_recommender")

    seed_everything(seed)
    _require_artifacts()

    # ---- Load data ----
    logger.info("Loading processed data …")
    mapping = IdMapping.load(PROCESSED / "id_mapping.json")
    train_df = pd.read_parquet(PROCESSED / "warm_train.parquet")
    val_df   = pd.read_parquet(PROCESSED / "warm_val.parquet")
    pop_counts = load_popularity(PROCESSED / "popularity.json")
    data_hash = (PROCESSED / "data_hash.txt").read_text().strip()
    commit = _git_commit()

    users, movies, _ = load_ml1m()

    # ---- Load base models ----
    logger.info("Loading ALS and content rankers …")
    als_data = np.load(PROCESSED / "als_factors.npz")
    als = ALSRanker(als_data["user_factors"], als_data["item_factors"])

    content_index = ContentIndex.load(PROCESSED / "content_index.faiss")
    user_profiles = np.load(PROCESSED / "content_user_profiles.npy")
    content_ranker = ContentRanker(content_index._embeddings, user_profiles)

    # ---- Build feature tables ----
    logger.info("Building item and user features …")
    item_feats = build_item_features(train_df, movies, mapping, pop_counts, liked_threshold)
    user_feats = build_user_features(train_df, users, mapping, liked_threshold)

    # ---- Train reranker ----
    logger.info("Training LGBMReranker (candidate_k=%d, n_estimators=%d) …",
                args.candidate_k, args.n_estimators)
    t0 = time.perf_counter()
    reranker = LGBMReranker.fit(
        als_ranker=als,
        content_ranker=content_ranker,
        train_df=train_df,
        target_df=val_df,
        mapping=mapping,
        item_feats=item_feats,
        user_feats=user_feats,
        candidate_k=args.candidate_k,
        liked_threshold=liked_threshold,
        seed=seed,
        num_leaves=args.num_leaves,
        n_estimators=args.n_estimators,
        learning_rate=args.lr,
    )
    elapsed = time.perf_counter() - t0
    logger.info("Reranker trained in %.1fs", elapsed)

    # Feature importance
    fi = reranker.feature_importance()
    logger.info("Top-5 features:\n%s", fi.head(5).to_string(index=False))

    # Save
    out_path = PROCESSED / "reranker.pkl"
    reranker.save(out_path)
    logger.info("Saved reranker → %s", out_path)

    params = dict(
        candidate_k=args.candidate_k,
        n_estimators=args.n_estimators,
        num_leaves=args.num_leaves,
        learning_rate=args.lr,
    )

    def _eval(name, ranker, target, split_name, out_parquet=None):
        logger.info("Evaluating %s on %s …", name, split_name)
        t = time.perf_counter()
        result = evaluate_recommender(
            score_fn=ranker.score_all,
            train_df=train_df,
            target_df=target,
            mapping=mapping,
            pop_counts=pop_counts,
            k_list=k_list,
            liked_threshold=liked_threshold,
            model_name=name,
            split_name=split_name,
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        logger.info("  done in %.1fs", time.perf_counter() - t)
        result.print_table()
        log_to_mlflow(result, params=params, data_hash=data_hash, git_commit=commit,
                      config_path=str(cfg_path), tracking_uri=tracking_uri,
                      experiment_name=experiment_name)
        if out_parquet:
            result.per_user.to_parquet(out_parquet, index=False)
        return result

    # Comparison: ALS vs reranker on validation
    print("\n" + "=" * 70)
    print("PHASE 5 RESULTS — COMPARISON ON VALIDATION SPLIT")
    print("=" * 70)
    _eval("als", als, val_df, "validation")
    _eval("lgbm_reranker", reranker, val_df, "validation",
          PROCESSED / "reranker_val_results.parquet")


if __name__ == "__main__":
    main()
