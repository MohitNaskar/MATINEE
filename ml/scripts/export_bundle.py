"""Export training artifacts into the deployable bundle at artifacts/v1/.

Reads from data/processed/ (outputs of train.py, build_index.py, export_onnx.py,
train_reranker.py) and writes the serving-ready bundle.

Usage::

    python scripts/export_bundle.py [--processed-dir data/processed] \
                                    [--out-dir artifacts/v1] \
                                    [--version 1]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

import numpy as np  # noqa: E402

from matinee_ml.bundle import SCHEMA_VERSION  # noqa: E402
from matinee_ml.features import FEATURE_COLS  # noqa: E402
from matinee_ml.utils import get_logger  # noqa: E402

logger = get_logger("export_bundle")

GENRE_LIST = [
    "Action", "Adventure", "Animation", "Children's", "Comedy",
    "Crime", "Documentary", "Drama", "Fantasy", "Film-Noir",
    "Horror", "Musical", "Mystery", "Romance", "Sci-Fi",
    "Thriller", "War", "Western",
]

DEFAULT_BLEND_CONFIG = {
    "min_seeds_for_foldin": 1,
    "als_alpha": 40.0,
    "als_regularization": 0.01,
    "candidate_k_per_source": 200,
    "reranker_top_k": 50,
}


# ---------------------------------------------------------------------------
# File hash
# ---------------------------------------------------------------------------

def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Source file checks
# ---------------------------------------------------------------------------

REQUIRED_SOURCES = [
    "content_index.faiss",
    "content_index_item_ids.npy",
    "content_index_embeddings.npy",
    "id_mapping.json",
    "als_factors.npz",
    "reranker.pkl",
    "popularity.json",
    "demographic_popularity.json",
    "encoder.onnx",
    "tokenizer.json",
]


def check_sources(proc_dir: Path) -> None:
    missing = [f for f in REQUIRED_SOURCES if not (proc_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing source artifacts in {proc_dir}:\n"
            + "\n".join(f"  {f}" for f in missing)
            + "\nRun train.py, build_index.py, train_reranker.py, export_onnx.py first."
        )


# ---------------------------------------------------------------------------
# Individual export helpers
# ---------------------------------------------------------------------------

def export_faiss_index(proc_dir: Path, out_dir: Path) -> None:
    shutil.copy(proc_dir / "content_index.faiss", out_dir / "faiss.index")
    shutil.copy(proc_dir / "content_index_item_ids.npy", out_dir / "item_ids.npy")
    shutil.copy(proc_dir / "content_index_embeddings.npy", out_dir / "embeddings.npy")
    logger.info("Exported FAISS index + item_ids + embeddings")


def export_id_mapping(proc_dir: Path, out_dir: Path) -> None:
    shutil.copy(proc_dir / "id_mapping.json", out_dir / "id_mappings.json")
    logger.info("Exported id_mappings.json")


def export_als_factors(proc_dir: Path, out_dir: Path) -> None:
    npz = np.load(proc_dir / "als_factors.npz")
    item_factors = npz["item_factors"].astype(np.float32)
    np.save(out_dir / "als_item_factors.npy", item_factors)
    logger.info("Exported als_item_factors.npy  shape=%s", item_factors.shape)


def export_reranker(proc_dir: Path, out_dir: Path) -> None:
    """Convert pickle-based LGBMReranker → LightGBM native text format."""
    import pickle
    with open(proc_dir / "reranker.pkl", "rb") as fh:
        reranker = pickle.load(fh)
    # LGBMRanker wraps a Booster exposed via .booster_
    booster = reranker._model.booster_
    booster.save_model(str(out_dir / "ranker.txt"))
    logger.info("Exported ranker.txt  (LGB native format)")


def export_popularity(proc_dir: Path, out_dir: Path, mapping) -> None:
    """Convert {movie_id_str: count} → (n_items,) float32 array."""
    raw: dict = json.loads((proc_dir / "popularity.json").read_text())
    n = mapping.n_items
    arr = np.zeros(n, dtype=np.float32)
    for mid_str, count in raw.items():
        idx = mapping.movie_id2idx.get(int(mid_str))
        if idx is not None:
            arr[idx] = float(count)
    np.save(out_dir / "popularity.npy", arr)
    logger.info("Exported popularity.npy  n_items=%d", n)


def export_onnx_encoder(proc_dir: Path, out_dir: Path) -> None:
    shutil.copy(proc_dir / "encoder.onnx", out_dir / "encoder.onnx")
    shutil.copy(proc_dir / "tokenizer.json", out_dir / "tokenizer.json")
    logger.info("Exported encoder.onnx + tokenizer.json")


def write_genre_vocabulary(out_dir: Path) -> None:
    vocab = {genre: idx for idx, genre in enumerate(GENRE_LIST)}
    (out_dir / "genre_vocabulary.json").write_text(json.dumps(vocab, indent=2))
    logger.info("Wrote genre_vocabulary.json  (%d genres)", len(vocab))


def write_feature_list(out_dir: Path) -> None:
    (out_dir / "feature_list.json").write_text(json.dumps(FEATURE_COLS, indent=2))
    logger.info("Wrote feature_list.json  (%d features)", len(FEATURE_COLS))


def write_blend_config(out_dir: Path) -> None:
    (out_dir / "blend_config.json").write_text(json.dumps(DEFAULT_BLEND_CONFIG, indent=2))
    logger.info("Wrote blend_config.json")


def copy_demographic_popularity(proc_dir: Path, out_dir: Path) -> None:
    shutil.copy(proc_dir / "demographic_popularity.json",
                out_dir / "demographic_popularity.json")
    logger.info("Exported demographic_popularity.json")


def export_item_features(proc_dir: Path, out_dir: Path, mapping) -> None:
    """Build (n_items, 3) float32 [log_pop, avg_rating, n_genres] from processed artifacts."""
    import json as _json

    import pandas as pd
    n = mapping.n_items

    # --- log_pop from popularity.json ---
    raw_pop: dict = _json.loads((proc_dir / "popularity.json").read_text())
    log_pop = np.zeros(n, dtype=np.float32)
    for mid_str, count in raw_pop.items():
        idx = mapping.movie_id2idx.get(int(mid_str))
        if idx is not None:
            log_pop[idx] = float(np.log1p(count))

    # --- avg_rating from warm_train ---
    train_df = pd.read_parquet(proc_dir / "warm_train.parquet")
    avg_rating = np.zeros(n, dtype=np.float32)
    count_rat = np.zeros(n, dtype=np.int32)
    for mid, r in zip(train_df["movie_id"].values, train_df["rating"].values):
        idx = mapping.movie_id2idx.get(int(mid))
        if idx is not None:
            avg_rating[idx] += float(r)
            count_rat[idx] += 1
    mask = count_rat > 0
    avg_rating[mask] /= count_rat[mask]

    # --- n_genres from movies_enriched ---
    movies_df = pd.read_parquet(proc_dir / "movies_enriched.parquet")
    n_genres = np.zeros(n, dtype=np.float32)
    for mid, genres in zip(movies_df["movie_id"].values, movies_df["genres"].values):
        idx = mapping.movie_id2idx.get(int(mid))
        if idx is None:
            continue
        if isinstance(genres, (list, np.ndarray)):
            n_genres[idx] = float(len(genres))
        elif isinstance(genres, str):
            n_genres[idx] = float(len(genres.split("|")))

    item_feats = np.column_stack([log_pop, avg_rating, n_genres]).astype(np.float32)
    np.save(out_dir / "item_features.npy", item_feats)
    logger.info("Exported item_features.npy  shape=%s", item_feats.shape)


def export_movies_meta(proc_dir: Path, out_dir: Path) -> None:
    """Write {movie_id_str: {title, genres}} for serving-time evidence building."""
    import json as _json

    import pandas as pd
    movies_df = pd.read_parquet(proc_dir / "movies_enriched.parquet")

    meta: dict = {}
    for _, row in movies_df.iterrows():
        mid_str = str(int(row["movie_id"]))
        genres = row["genres"]
        if isinstance(genres, (list, np.ndarray)):
            genre_list = []
            for g in genres:
                gs = str(g).strip()
                # strip leading [" and trailing "] artefacts from storage format
                gs = gs.lstrip('["').rstrip('"]').strip('"').strip("'")
                # re-parse if it looks like a JSON fragment
                try:
                    parsed = _json.loads('["' + gs + '"]')
                    genre_list.append(parsed[0])
                except Exception:
                    if gs:
                        genre_list.append(gs)
        elif isinstance(genres, str):
            try:
                genre_list = _json.loads(genres)
            except Exception:
                genre_list = genres.split("|")
        else:
            genre_list = []

        meta[mid_str] = {"title": str(row["title"]), "genres": genre_list}

    (out_dir / "movies_meta.json").write_text(_json.dumps(meta))
    logger.info("Exported movies_meta.json  (%d movies)", len(meta))


# ---------------------------------------------------------------------------
# Config / manifest
# ---------------------------------------------------------------------------

BUNDLE_FILES_TO_CHECKSUM = [
    "faiss.index", "item_ids.npy", "embeddings.npy",
    "id_mappings.json", "als_item_factors.npy", "ranker.txt",
    "popularity.npy", "demographic_popularity.json",
    "genre_vocabulary.json", "encoder.onnx", "tokenizer.json",
    "feature_list.json", "blend_config.json",
    "item_features.npy", "movies_meta.json",
]


def write_config(
    out_dir: Path,
    bundle_version: str,
    proc_dir: Path,
) -> None:
    checksums = {}
    for fname in BUNDLE_FILES_TO_CHECKSUM:
        fpath = out_dir / fname
        if fpath.exists():
            checksums[fname] = file_sha256(fpath)

    # Try to get git commit
    try:
        git_commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ML_ROOT, stderr=subprocess.DEVNULL,
        ).decode().strip()
    except Exception:
        git_commit = "unknown"

    # Read dataset hash if available
    data_hash_path = proc_dir / "data_hash.txt"
    dataset_hash = data_hash_path.read_text().strip() if data_hash_path.exists() else "unknown"

    config = {
        "schema_version": SCHEMA_VERSION,
        "bundle_version": bundle_version,
        "training_date": datetime.datetime.utcnow().isoformat() + "Z",
        "git_commit": git_commit,
        "dataset_hash": dataset_hash,
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "feature_count": len(FEATURE_COLS),
        "checksums": checksums,
    }
    (out_dir / "config.json").write_text(json.dumps(config, indent=2))
    logger.info("Wrote config.json  (git=%s)", git_commit)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Export ML bundle to artifacts/")
    parser.add_argument(
        "--processed-dir", default=str(ML_ROOT / "data" / "processed"),
        help="Directory containing training outputs",
    )
    parser.add_argument(
        "--out-dir", default=str(ML_ROOT / "artifacts" / "v1"),
        help="Destination bundle directory",
    )
    parser.add_argument("--version", default="1", help="Bundle version string")
    args = parser.parse_args()

    proc_dir = Path(args.processed_dir)
    out_dir  = Path(args.out_dir)

    logger.info("Checking source artifacts in %s …", proc_dir)
    check_sources(proc_dir)

    out_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Exporting bundle → %s", out_dir)

    # Load mapping once (needed for popularity conversion)
    from matinee_ml.data.mapping import IdMapping
    mapping = IdMapping.load(proc_dir / "id_mapping.json")

    export_faiss_index(proc_dir, out_dir)
    export_id_mapping(proc_dir, out_dir)
    export_als_factors(proc_dir, out_dir)
    export_reranker(proc_dir, out_dir)
    export_popularity(proc_dir, out_dir, mapping)
    export_onnx_encoder(proc_dir, out_dir)
    copy_demographic_popularity(proc_dir, out_dir)
    export_item_features(proc_dir, out_dir, mapping)
    export_movies_meta(proc_dir, out_dir)
    write_genre_vocabulary(out_dir)
    write_feature_list(out_dir)
    write_blend_config(out_dir)
    write_config(out_dir, args.version, proc_dir)

    # Report bundle size
    total_bytes = sum(f.stat().st_size for f in out_dir.iterdir() if f.is_file())
    logger.info(
        "Bundle export complete: %d files, %.1f MB total",
        len(list(out_dir.iterdir())),
        total_bytes / 1e6,
    )
    print(f"\nBundle ready: {out_dir}  ({total_bytes / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
