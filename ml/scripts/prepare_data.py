"""Prepare all data artifacts for training.

Runs the full data pipeline:
  1. Load ML-1M (download if needed)
  2. Cold-split: hold out 20% of users (stratified by age_group × gender)
  3. ID mapping: contiguous indices for warm users and all movies
  4. Temporal split on warm users: 80/10/10 by timestamp (ties broken by movie_id)
  5. Build CSR matrices (full ratings + liked-only) for train, val, test
  6. Compute popularity and demographic-popularity tables from warm-train only
  7. Save everything to data/processed/

Usage:
    python scripts/prepare_data.py [--config configs/base.yaml] [--out data/processed]

Output files:
    data/processed/
        id_mapping.json
        warm_train.parquet
        warm_val.parquet
        warm_test.parquet
        cold_users.parquet
        cold_ratings.parquet
        popularity.json
        demographic_popularity.json
        data_hash.txt
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from matinee_ml.data import (
    build_csr,
    build_demographic_popularity,
    build_id_mapping,
    build_liked_csr,
    build_popularity_table,
    cold_split,
    load_ml1m,
    ratings_to_indices,
    save_demographic_popularity,
    save_popularity,
    temporal_split,
)
from matinee_ml.utils import get_logger, file_hash, seed_everything

logger = get_logger("prepare_data")


def _data_hash(raw_dir: Path) -> str:
    """SHA-256 of the first 10,000 bytes of ratings.dat — stable dataset fingerprint."""
    return file_hash(raw_dir / "ratings.dat", n_bytes=10_000)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare ML-1M data artifacts")
    parser.add_argument("--config", default="configs/base.yaml")
    parser.add_argument("--out", default="data/processed")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.is_absolute():
        cfg_path = Path(__file__).resolve().parents[1] / cfg_path
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}

    seed = cfg.get("seed", 42)
    seed_everything(seed)

    out = Path(args.out)
    if not out.is_absolute():
        out = Path(__file__).resolve().parents[1] / out
    out.mkdir(parents=True, exist_ok=True)

    split_cfg = cfg.get("splits", {})
    val_frac = split_cfg.get("val_frac", 0.10)
    test_frac = split_cfg.get("test_frac", 0.10)
    cold_frac = split_cfg.get("cold_frac", 0.20)
    liked_threshold = cfg.get("liked_threshold", 4)

    # ------------------------------------------------------------------ #
    # 1. Load
    # ------------------------------------------------------------------ #
    logger.info("Loading ML-1M …")
    users, movies, ratings = load_ml1m()
    logger.info(
        "Loaded %d users, %d movies, %d ratings", len(users), len(movies), len(ratings)
    )

    # Compute and save dataset hash
    from matinee_ml.data.loader import _RAW_DIR
    h = _data_hash(_RAW_DIR)
    (out / "data_hash.txt").write_text(h)
    logger.info("Data hash: %s", h)

    # ------------------------------------------------------------------ #
    # 2. Cold split
    # ------------------------------------------------------------------ #
    logger.info("Cold-splitting %.0f%% of users …", cold_frac * 100)
    warm_users, cold_users, warm_ratings, cold_ratings = cold_split(
        users, ratings,
        cold_frac=cold_frac,
        stratify_by=["age_group", "gender"],
        seed=seed,
    )
    logger.info(
        "Warm users: %d  |  Cold users: %d  |  Warm ratings: %d  |  Cold ratings: %d",
        len(warm_users), len(cold_users), len(warm_ratings), len(cold_ratings),
    )

    # ------------------------------------------------------------------ #
    # 3. ID mapping (over ALL movies, warm users only)
    # ------------------------------------------------------------------ #
    logger.info("Building ID mapping …")
    mapping = build_id_mapping(warm_users, movies)
    mapping.save(out / "id_mapping.json")
    logger.info(
        "ID mapping: %d users, %d items", mapping.n_users, mapping.n_items
    )

    # ------------------------------------------------------------------ #
    # 4. Temporal split (warm users only)
    # ------------------------------------------------------------------ #
    logger.info("Temporal split (%.0f/%.0f/%.0f) …",
                (1 - val_frac - test_frac) * 100, val_frac * 100, test_frac * 100)
    train, val, test = temporal_split(warm_ratings, val_frac=val_frac, test_frac=test_frac)
    logger.info(
        "Train: %d  |  Val: %d  |  Test: %d", len(train), len(val), len(test)
    )

    # Save splits as parquet
    train.to_parquet(out / "warm_train.parquet", index=False)
    val.to_parquet(out / "warm_val.parquet", index=False)
    test.to_parquet(out / "warm_test.parquet", index=False)
    cold_users.to_parquet(out / "cold_users.parquet", index=False)
    cold_ratings.to_parquet(out / "cold_ratings.parquet", index=False)

    # ------------------------------------------------------------------ #
    # 5. CSR matrices
    # ------------------------------------------------------------------ #
    logger.info("Building CSR matrices …")
    # Only warm users appear in the mapping; drop cold users from warm splits
    # (should be zero, but guard anyway)
    train_warm = train[train["user_id"].isin(mapping.user_id2idx)]
    val_warm = val[val["user_id"].isin(mapping.user_id2idx)]
    test_warm = test[test["user_id"].isin(mapping.user_id2idx)]

    u_tr, i_tr, r_tr = ratings_to_indices(train_warm, mapping)
    u_va, i_va, r_va = ratings_to_indices(val_warm, mapping)
    u_te, i_te, r_te = ratings_to_indices(test_warm, mapping)

    train_csr = build_csr(u_tr, i_tr, r_tr, mapping.n_users, mapping.n_items)
    val_csr = build_csr(u_va, i_va, r_va, mapping.n_users, mapping.n_items)
    test_csr = build_csr(u_te, i_te, r_te, mapping.n_users, mapping.n_items)
    train_liked = build_liked_csr(
        u_tr, i_tr, r_tr, mapping.n_users, mapping.n_items, threshold=liked_threshold
    )

    import scipy.sparse as sp
    sp.save_npz(str(out / "train_csr.npz"), train_csr)
    sp.save_npz(str(out / "val_csr.npz"), val_csr)
    sp.save_npz(str(out / "test_csr.npz"), test_csr)
    sp.save_npz(str(out / "train_liked_csr.npz"), train_liked)
    logger.info(
        "CSR shapes — train %s, val %s, test %s, liked %s",
        train_csr.shape, val_csr.shape, test_csr.shape, train_liked.shape,
    )

    # ------------------------------------------------------------------ #
    # 6. Popularity tables (warm-train only)
    # ------------------------------------------------------------------ #
    logger.info("Building popularity tables …")
    pop = build_popularity_table(train_warm, movies, liked_threshold=liked_threshold)
    save_popularity(pop, out / "popularity.json")
    logger.info(
        "Popularity: %d movies, max_liked=%d, zero_count=%d",
        len(pop), pop.max(), (pop == 0).sum(),
    )

    demo_pop = build_demographic_popularity(
        train_warm, warm_users, movies, liked_threshold=liked_threshold
    )
    save_demographic_popularity(demo_pop, out / "demographic_popularity.json")
    logger.info("Demographic popularity: %d cells", len(demo_pop))

    # ------------------------------------------------------------------ #
    # Summary
    # ------------------------------------------------------------------ #
    print("\n── Phase 1 Data Preparation Complete ─────────────────────────")
    print(f"Output dir  : {out}")
    print(f"Warm users  : {mapping.n_users:,}")
    print(f"Cold users  : {len(cold_users):,}")
    print(f"All movies  : {mapping.n_items:,}")
    print(f"Train rows  : {len(train):,}")
    print(f"Val rows    : {len(val):,}")
    print(f"Test rows   : {len(test):,}")
    print(f"Cold rows   : {len(cold_ratings):,}")
    print(f"Liked train : {train_liked.nnz:,}")
    print(f"Demo cells  : {len(demo_pop)}")
    print(f"Data hash   : {h[:16]}…")
    print("────────────────────────────────────────────────────────────────")


if __name__ == "__main__":
    main()
