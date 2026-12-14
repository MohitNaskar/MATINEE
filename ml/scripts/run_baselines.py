"""Evaluate all Phase 3 baselines on the validation split.

Usage:
    python scripts/run_baselines.py [--config configs/base.yaml]

Outputs:
    - Combined results table printed to stdout
    - Per-baseline MLflow runs in mlruns/
    - data/processed/baseline_results.parquet (summary table)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import scipy.sparse as sp
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import (
    IdMapping,
    build_demographic_popularity,
    load_demographic_popularity,
    load_ml1m,
    load_popularity,
)
from matinee_ml.eval import EvalResult, _git_commit, evaluate_recommender, log_to_mlflow
from matinee_ml.models.baselines import (
    DemographicPopRanker,
    GenreMatchRanker,
    ItemItemCFRanker,
    PopularityRanker,
    RandomRanker,
)
from matinee_ml.utils import get_logger, seed_everything

logger = get_logger("run_baselines")
PROCESSED = ML_ROOT / "data" / "processed"


def _require_processed() -> None:
    if not (PROCESSED / "warm_train.parquet").exists():
        print("ERROR: Run  python scripts/prepare_data.py  first.")
        sys.exit(1)


def _print_combined_table(results: list[EvalResult], k_list: list[int]) -> None:
    print("\n" + "=" * 100)
    print("PHASE 3 BASELINE RESULTS — VALIDATION SPLIT")
    print("=" * 100)

    # Header
    metric_names = ["ndcg", "recall", "hit_rate", "map"]
    col_width = 8
    model_width = 25
    header = f"{'Model':<{model_width}}"
    for k in k_list:
        for m in metric_names:
            header += f"  {m+'@'+str(k):>{col_width}}"
        header += f"  {'cov@'+str(k):>{col_width}}"
    print(header)
    print("-" * len(header))

    rows_data = []
    for r in results:
        row = f"{r.model_name:<{model_width}}"
        row_dict: dict = {"model": r.model_name}
        for k in k_list:
            for m in metric_names:
                key = f"{m}@{k}"
                val = r.summary.get(key, (0.0, 0.0, 0.0))[0]
                row += f"  {val:>{col_width}.4f}"
                row_dict[key] = val
            cov = r.coverage.get(k, 0.0)
            row += f"  {cov:>{col_width}.4f}"
            row_dict[f"cov@{k}"] = cov
        print(row)
        rows_data.append(row_dict)

    print("=" * len(header))
    print(f"\nAll metrics: mean over users | 95% bootstrap CI available per model")

    summary_df = pd.DataFrame(rows_data)
    out_path = PROCESSED / "baseline_results.parquet"
    summary_df.to_parquet(out_path, index=False)
    print(f"Saved → {out_path}")


def main() -> None:
    cfg_path = ML_ROOT / "configs" / "base.yaml"
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    seed = cfg.get("seed", 42)
    liked_threshold = cfg.get("liked_threshold", 4)
    k_list: list[int] = cfg.get("eval", {}).get("top_k", [10, 50, 100])
    n_bootstrap: int = cfg.get("eval", {}).get("bootstrap_n", 500)
    seed_everything(seed)

    _require_processed()

    # ---- Load processed data ----
    logger.info("Loading processed data …")
    mapping = IdMapping.load(PROCESSED / "id_mapping.json")
    train_df = pd.read_parquet(PROCESSED / "warm_train.parquet")
    val_df = pd.read_parquet(PROCESSED / "warm_val.parquet")
    train_csr = sp.load_npz(str(PROCESSED / "train_csr.npz"))
    liked_csr = sp.load_npz(str(PROCESSED / "train_liked_csr.npz"))
    pop_counts = load_popularity(PROCESSED / "popularity.json")
    demo_pop = load_demographic_popularity(PROCESSED / "demographic_popularity.json")
    data_hash = (PROCESSED / "data_hash.txt").read_text().strip()

    # Also load warm_users for demographics
    cold_users_path = PROCESSED / "cold_users.parquet"
    warm_users_all = load_ml1m()[0]  # all users
    cold_ids = set(pd.read_parquet(cold_users_path)["user_id"]) if cold_users_path.exists() else set()
    warm_users = warm_users_all[~warm_users_all["user_id"].isin(cold_ids)].copy()

    # Also load movies for genre baseline
    _, movies, _ = load_ml1m()

    tracking_uri = str(ML_ROOT / cfg.get("mlflow", {}).get("tracking_uri", "mlruns"))
    experiment_name = cfg.get("mlflow", {}).get("experiment_name", "matinee_recommender")
    commit = _git_commit()

    def _eval(name: str, ranker, description: str = "") -> EvalResult:
        logger.info("Evaluating %s …", name)
        t0 = time.perf_counter()
        result = evaluate_recommender(
            score_fn=ranker.score_all,
            train_df=train_df,
            target_df=val_df,
            mapping=mapping,
            pop_counts=pop_counts,
            k_list=k_list,
            liked_threshold=liked_threshold,
            model_name=name,
            split_name="validation",
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        elapsed = time.perf_counter() - t0
        logger.info("  %s done in %.1fs | evaluated %d users", name, elapsed, result.n_users_evaluated)
        log_to_mlflow(
            result,
            params={"description": description},
            data_hash=data_hash,
            git_commit=commit,
            config_path=str(cfg_path),
            tracking_uri=tracking_uri,
            experiment_name=experiment_name,
        )
        return result

    all_results: list[EvalResult] = []

    # ── 1. Random ──────────────────────────────────────────────────────────
    all_results.append(
        _eval("random", RandomRanker(mapping.n_items, seed=seed), "Random baseline")
    )

    # ── 2. Global popularity ───────────────────────────────────────────────
    all_results.append(
        _eval(
            "popularity",
            PopularityRanker.from_data(pop_counts, mapping),
            "Global liked-count popularity",
        )
    )

    # ── 3. Demographic popularity ──────────────────────────────────────────
    all_results.append(
        _eval(
            "demo_popularity",
            DemographicPopRanker.from_data(pop_counts, demo_pop, warm_users, mapping),
            "Per-(age_group,gender) liked-count popularity",
        )
    )

    # ── 4. Genre match ─────────────────────────────────────────────────────
    logger.info("Building GenreMatchRanker …")
    genre_ranker = GenreMatchRanker.from_data(train_df, movies, mapping, liked_threshold)
    all_results.append(_eval("genre_match", genre_ranker, "Cosine genre-profile match"))

    # ── 5a. Item-item CF (cosine) ──────────────────────────────────────────
    logger.info("Building ItemItemCF (cosine) …")
    ii_cosine = ItemItemCFRanker.from_data(train_csr, liked_csr, similarity="cosine")
    all_results.append(_eval("ii_cf_cosine", ii_cosine, "Item-item CF, cosine similarity"))

    # ── 5b. Item-item CF (Pearson / adjusted cosine) ──────────────────────
    logger.info("Building ItemItemCF (Pearson) …")
    ii_pearson = ItemItemCFRanker.from_data(train_csr, liked_csr, similarity="pearson")
    all_results.append(_eval("ii_cf_pearson", ii_pearson, "Item-item CF, adjusted-cosine (Pearson)"))

    # ── Print combined table ───────────────────────────────────────────────
    _print_combined_table(all_results, k_list)


if __name__ == "__main__":
    main()
