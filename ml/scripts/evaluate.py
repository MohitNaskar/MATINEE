"""Evaluate a recommender model on the validation or test split.

Usage:
    python scripts/evaluate.py --model random --split validation
    python scripts/evaluate.py --model artifacts/v1 --split validation
    python scripts/evaluate.py --model random --split test --final   # guarded

The --split test flag requires --final to prevent accidental test-set evaluation
during development.  The --final flag is logged to MLflow as a param.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import scipy.sparse as sp
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import IdMapping, load_popularity
from matinee_ml.eval import (
    EvalResult,
    evaluate_recommender,
    log_to_mlflow,
    _git_commit,
)
from matinee_ml.utils import get_logger, file_hash, seed_everything

logger = get_logger("evaluate")

PROCESSED = ML_ROOT / "data" / "processed"


def _load_model(model_arg: str, mapping: IdMapping, train_csr, pop_counts):
    """Load a Ranker by name or path.

    Names recognised in Phase 2–3:
        random              → RandomRanker
        popularity          → PopularityRanker
        demo_popularity     → DemographicPopularityRanker
    Paths ending in .pkl or a directory are loaded from disk.
    """
    # Lazy import to avoid heavy deps when not needed
    if model_arg == "random":
        from matinee_ml.models.baselines import RandomRanker
        return RandomRanker(mapping.n_items)
    if model_arg == "popularity":
        from matinee_ml.models.baselines import PopularityRanker
        return PopularityRanker(pop_counts)
    if model_arg in ("genre", "genre_match"):
        raise NotImplementedError("Genre baseline requires movies DataFrame; use --model popularity for now")
    # Try loading from path
    p = Path(model_arg)
    if p.exists():
        import pickle
        with p.open("rb") as f:
            return pickle.load(f)
    raise ValueError(
        f"Unknown model '{model_arg}'. "
        "Available names: random, popularity. "
        "Or pass a path to a pickled Ranker."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a Matinée recommender")
    parser.add_argument("--model", required=True, help="Model name or artifact path")
    parser.add_argument(
        "--split", choices=["validation", "test"], default="validation"
    )
    parser.add_argument(
        "--final", action="store_true",
        help="Required when --split test.  Logged to MLflow."
    )
    parser.add_argument("--config", default="configs/base.yaml")
    parser.add_argument("--processed-dir", default=str(PROCESSED))
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument("--k", nargs="+", type=int, default=[10, 50, 100])
    args = parser.parse_args()

    if args.split == "test" and not args.final:
        print(
            "ERROR: --split test requires --final to prevent accidental test-set leakage.\n"
            "       Use --split validation during development."
        )
        sys.exit(1)

    cfg_path = ML_ROOT / args.config
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    seed = cfg.get("seed", 42)
    liked_threshold = cfg.get("liked_threshold", 4)
    seed_everything(seed)

    proc = Path(args.processed_dir)
    if not proc.exists():
        print(f"ERROR: Processed data dir not found: {proc}")
        print("       Run:  python scripts/prepare_data.py")
        sys.exit(1)

    logger.info("Loading processed data from %s …", proc)
    mapping = IdMapping.load(proc / "id_mapping.json")
    train_df = pd.read_parquet(proc / "warm_train.parquet")
    target_df = pd.read_parquet(
        proc / ("warm_val.parquet" if args.split == "validation" else "warm_test.parquet")
    )
    train_csr = sp.load_npz(str(proc / "train_csr.npz"))
    pop_counts = load_popularity(proc / "popularity.json")

    data_hash = (proc / "data_hash.txt").read_text().strip() if (proc / "data_hash.txt").exists() else ""

    logger.info("Loading model: %s …", args.model)
    model = _load_model(args.model, mapping, train_csr, pop_counts)

    result = evaluate_recommender(
        score_fn=model.score_all,
        train_df=train_df,
        target_df=target_df,
        mapping=mapping,
        pop_counts=pop_counts,
        k_list=args.k,
        liked_threshold=liked_threshold,
        model_name=args.model,
        split_name=args.split,
        n_bootstrap=cfg.get("eval", {}).get("bootstrap_n", 500),
        seed=seed,
    )

    result.print_table()

    if not args.no_mlflow:
        log_to_mlflow(
            result,
            params={"final": args.final, "config": str(cfg_path)},
            data_hash=data_hash,
            git_commit=_git_commit(),
            config_path=str(cfg_path),
            tracking_uri=str(ML_ROOT / cfg.get("mlflow", {}).get("tracking_uri", "mlruns")),
            experiment_name=cfg.get("mlflow", {}).get("experiment_name", "matinee_recommender"),
        )
        logger.info("Logged to MLflow (%s)", ML_ROOT / "mlruns")


if __name__ == "__main__":
    main()
