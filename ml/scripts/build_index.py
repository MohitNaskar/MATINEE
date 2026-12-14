"""Build content embeddings and FAISS inner-product index.

Usage:
    python scripts/build_index.py [--model all-MiniLM-L6-v2] [--movies-parquet data/processed/movies.parquet]

Output:
    data/processed/content_index.faiss
    data/processed/content_index_item_ids.npy
    data/processed/content_index_embeddings.npy
    data/cache/emb_{model}_{hash}.npy        (embedding cache, re-used on reruns)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

from matinee_ml.data import IdMapping, build_film_text, load_ml1m
from matinee_ml.models.content import ContentIndex, ContentRanker, embed_texts
from matinee_ml.utils import get_logger

logger = get_logger("build_index")
PROCESSED = ML_ROOT / "data" / "processed"
CACHE_DIR = ML_ROOT / "data" / "cache"


def _require_processed() -> None:
    if not (PROCESSED / "id_mapping.json").exists():
        print("ERROR: Run  python scripts/prepare_data.py  first.")
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build content embeddings + FAISS index")
    parser.add_argument("--model", default="all-MiniLM-L6-v2", help="Sentence-transformers model name")
    parser.add_argument(
        "--movies-parquet",
        default=None,
        help="Path to movies parquet (title, year, genres, [plot]). Falls back to ML1M.",
    )
    parser.add_argument("--config", default=str(ML_ROOT / "configs" / "base.yaml"))
    parser.add_argument("--batch-size", type=int, default=256)
    args = parser.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    model_name: str = args.model or cfg.get("content", {}).get("model_name", "all-MiniLM-L6-v2")

    _require_processed()

    # ---- Load movies ----
    if args.movies_parquet and Path(args.movies_parquet).exists():
        logger.info("Loading movies from %s", args.movies_parquet)
        movies = pd.read_parquet(args.movies_parquet)
    else:
        # Fall back to ML1M (title + genres, no plots)
        logger.info("No movies parquet provided — using ML1M title+genres")
        _, movies, _ = load_ml1m()

    mapping = IdMapping.load(PROCESSED / "id_mapping.json")
    logger.info("Movies loaded: %d rows", len(movies))

    # ---- Build film texts ----
    film_texts_series = build_film_text(movies)   # indexed by movie_id
    film_texts_series = film_texts_series[film_texts_series.index.isin(mapping.movie_id2idx)]

    # Align to mapping order: item_idx 0,1,...,n_items-1
    ordered_texts: list[str] = []
    ordered_item_ids: list[int] = []
    for movie_id, item_idx in sorted(mapping.movie_id2idx.items(), key=lambda x: x[1]):
        text = film_texts_series.get(movie_id, f"Movie {movie_id}")
        ordered_texts.append(text)
        ordered_item_ids.append(item_idx)
    item_ids = np.array(ordered_item_ids, dtype=np.int32)

    logger.info("Building text embeddings for %d films using %s …", len(ordered_texts), model_name)
    t0 = time.perf_counter()
    embeddings = embed_texts(
        ordered_texts,
        model_name=model_name,
        cache_dir=CACHE_DIR,
        batch_size=args.batch_size,
    )
    elapsed = time.perf_counter() - t0
    logger.info("Embeddings ready: shape=%s, dtype=%s  (%.1fs)", embeddings.shape, embeddings.dtype, elapsed)

    # ---- Verify L2 norms ≈ 1 ----
    norms = np.linalg.norm(embeddings, axis=1)
    max_norm_err = float(np.max(np.abs(norms - 1.0)))
    logger.info("Max |norm - 1|: %.2e (should be < 1e-5)", max_norm_err)
    if max_norm_err > 1e-4:
        logger.warning("Embeddings may not be L2-normalised; re-normalising …")
        embeddings /= norms[:, None]

    # ---- Build FAISS index ----
    logger.info("Building FAISS IndexFlatIP …")
    t1 = time.perf_counter()
    index = ContentIndex(embeddings, item_ids)
    elapsed2 = time.perf_counter() - t1
    logger.info("Index built: %d vectors, dim=%d  (%.2fs)", index.n_items, index.dim, elapsed2)

    # ---- Quick parity check ----
    test_query = embeddings[:5]
    faiss_scores, faiss_items = index.query(test_query, k=10)
    bf_scores, bf_items = index.brute_force_query(test_query, k=10)
    n_match = int(np.sum(faiss_items == bf_items))
    logger.info("FAISS vs brute-force parity: %d/%d top-10 results match", n_match, faiss_items.size)
    if n_match < faiss_items.size * 0.9:
        logger.warning("Low parity — investigate before proceeding")

    # ---- Save ----
    out_path = PROCESSED / "content_index.faiss"
    index.save(out_path)
    logger.info("Saved content index → %s", out_path)

    # ---- Build ContentRanker (needs train data) ----
    train_parquet = PROCESSED / "warm_train.parquet"
    if train_parquet.exists():
        train_df = pd.read_parquet(train_parquet)
        liked_threshold: int = cfg.get("liked_threshold", 4)
        logger.info("Building ContentRanker user profiles …")
        content_ranker = ContentRanker.from_data(
            embeddings, train_df, mapping, liked_threshold=liked_threshold
        )
        profile_path = PROCESSED / "content_user_profiles.npy"
        np.save(str(profile_path), content_ranker._profiles)
        logger.info("Saved user profiles → %s  shape=%s", profile_path, content_ranker._profiles.shape)
    else:
        logger.warning("warm_train.parquet not found — skipping user profile build")

    print(f"\nContent index built successfully.")
    print(f"  Films indexed : {index.n_items}")
    print(f"  Embedding dim : {index.dim}")
    print(f"  FAISS/BF parity: {n_match}/{faiss_items.size}")


if __name__ == "__main__":
    main()
