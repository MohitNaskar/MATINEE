"""Train ALS collaborative filtering model.

Usage:
    # Tune hyperparameters (18-trial grid, logs every trial to MLflow):
    python scripts/train.py --tune

    # Train with specific parameters:
    python scripts/train.py --factors 128 --reg 0.01 --iterations 20 --alpha 40

    # Evaluate on validation set after training:
    python scripts/train.py --factors 128 --eval

Outputs:
    data/processed/als_factors.npz   (user_factors, item_factors arrays)
    MLflow runs in mlruns/
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")

from matinee_ml.data import IdMapping, load_popularity
from matinee_ml.eval import EvalResult, _git_commit, evaluate_recommender, log_to_mlflow
from matinee_ml.models.als import ALSRanker, tune_als
from matinee_ml.utils import get_logger, seed_everything

logger = get_logger("train_als")
PROCESSED = ML_ROOT / "data" / "processed"


def _require_processed() -> None:
    if not (PROCESSED / "warm_train.parquet").exists():
        print("ERROR: Run  python scripts/prepare_data.py  first.")
        sys.exit(1)


def save_als(ranker: ALSRanker, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "als_factors.npz"
    np.savez(path, user_factors=ranker._uf, item_factors=ranker._if)
    logger.info("Saved ALS factors → %s", path)
    return path


def load_als(out_dir: Path) -> ALSRanker:
    path = out_dir / "als_factors.npz"
    data = np.load(path)
    return ALSRanker(data["user_factors"], data["item_factors"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ALS collaborative filtering model")
    parser.add_argument("--tune", action="store_true", help="Run hyperparameter grid search")
    parser.add_argument("--factors", type=int, default=128)
    parser.add_argument("--reg", type=float, default=0.01)
    parser.add_argument("--iterations", type=int, default=20)
    parser.add_argument("--alpha", type=float, default=40.0)
    parser.add_argument("--eval", action="store_true", help="Evaluate on validation after training")
    parser.add_argument("--config", type=str, default=str(ML_ROOT / "configs" / "base.yaml"))
    args = parser.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    seed = cfg.get("seed", 42)
    liked_threshold = cfg.get("liked_threshold", 4)
    k_list: list[int] = cfg.get("eval", {}).get("top_k", [10, 50, 100])
    n_bootstrap: int = cfg.get("eval", {}).get("bootstrap_n", 200)
    als_cfg = cfg.get("als", {})
    tracking_uri = str(ML_ROOT / cfg.get("mlflow", {}).get("tracking_uri", "mlruns"))
    experiment_name = cfg.get("mlflow", {}).get("experiment_name", "matinee_recommender")

    seed_everything(seed)
    _require_processed()

    logger.info("Loading processed data …")
    mapping = IdMapping.load(PROCESSED / "id_mapping.json")
    train_df = pd.read_parquet(PROCESSED / "warm_train.parquet")
    val_df = pd.read_parquet(PROCESSED / "warm_val.parquet")
    train_csr = sp.load_npz(str(PROCESSED / "train_csr.npz"))
    pop_counts = load_popularity(PROCESSED / "popularity.json")
    data_hash = (PROCESSED / "data_hash.txt").read_text().strip()
    commit = _git_commit()

    if args.tune:
        logger.info("Tuning ALS hyperparameters …")
        t0 = time.perf_counter()
        best_ranker, best_params = tune_als(
            train_csr=train_csr,
            val_df=val_df,
            train_df=train_df,
            mapping=mapping,
            pop_counts=pop_counts,
            liked_threshold=liked_threshold,
            k_list=k_list,
            n_bootstrap=n_bootstrap,
            seed=seed,
            tracking_uri=tracking_uri,
            experiment_name=experiment_name,
        )
        elapsed = time.perf_counter() - t0
        logger.info("Tuning complete in %.1fs. Best params: %s", elapsed, best_params)
        ranker = best_ranker
        params = best_params
    else:
        params = dict(
            factors=args.factors or als_cfg.get("factors", 128),
            regularization=args.reg or als_cfg.get("regularization", 0.01),
            iterations=args.iterations or als_cfg.get("iterations", 20),
            alpha=args.alpha or als_cfg.get("alpha", 40.0),
        )
        logger.info("Training ALS with params: %s", params)
        t0 = time.perf_counter()
        ranker = ALSRanker.fit(
            train_csr,
            factors=params["factors"],
            regularization=params["regularization"],
            iterations=params["iterations"],
            alpha=params["alpha"],
            seed=seed,
            show_progress=True,
        )
        elapsed = time.perf_counter() - t0
        logger.info("ALS training done in %.1fs", elapsed)

    save_als(ranker, PROCESSED)

    if args.eval or args.tune:
        logger.info("Evaluating ALS on validation split …")
        result = evaluate_recommender(
            score_fn=ranker.score_all,
            train_df=train_df,
            target_df=val_df,
            mapping=mapping,
            pop_counts=pop_counts,
            k_list=k_list,
            liked_threshold=liked_threshold,
            model_name="als",
            split_name="validation",
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        result.print_table()
        log_to_mlflow(
            result,
            params=params,
            data_hash=data_hash,
            git_commit=commit,
            config_path=str(cfg_path),
            tracking_uri=tracking_uri,
            experiment_name=experiment_name,
        )
        # Save per-user parquet
        out_path = PROCESSED / "als_val_results.parquet"
        result.per_user.to_parquet(out_path, index=False)
        logger.info("Per-user results → %s", out_path)


if __name__ == "__main__":
    main()
