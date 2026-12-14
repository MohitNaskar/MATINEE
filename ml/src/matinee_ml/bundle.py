"""Model bundle: load a pre-trained artifact directory for serving.

Loading the bundle must NOT import: torch, sentence_transformers, mlflow, implicit.
Allowed serving deps: numpy, scipy, faiss, lightgbm, onnxruntime, tokenizers.

Usage::

    bundle = load_bundle("ml/artifacts/v1")
    # → Bundle with content_index, als_item_factors, lgbm_booster, onnx_encoder,
    #     mapping, global_popularity, demo_popularity, feature_names, ...

    # Skip loading encoder.onnx into RAM (~186 MB saving; not used in hot path):
    bundle = load_bundle("ml/artifacts/v1", skip_encoder=True)
    # or set env var ML_SKIP_ONNX=true (used by the Docker image)
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "1"

# Files that must be present in every valid bundle
REQUIRED_FILES = [
    "faiss.index",
    "item_ids.npy",
    "id_mappings.json",
    "als_item_factors.npy",
    "ranker.txt",
    "popularity.npy",
    "demographic_popularity.json",
    "genre_vocabulary.json",
    "encoder.onnx",
    "tokenizer.json",
    "feature_list.json",
    "blend_config.json",
    "item_features.npy",
    "movies_meta.json",
    "config.json",
]


@dataclass
class Bundle:
    """All serving-time artifacts loaded from an artifact directory.

    Fields intentionally hold raw arrays so the serving layer can build
    higher-level objects (ColdStartRanker, etc.) without knowing about
    the bundle internals.
    """

    # Content retrieval
    content_index: object          # matinee_ml.models.content.ContentIndex
    embeddings: np.ndarray         # (n_items, 384) L2-normalised float32

    # Collaborative filtering
    als_item_factors: np.ndarray   # (n_items, d) float32

    # LightGBM reranker
    lgbm_booster: object           # lgb.Booster
    feature_names: list[str]

    # ONNX text encoder (serving-safe; None when ML_SKIP_ONNX=true)
    onnx_encoder: Optional[object]  # ONNXTextEncoder | None

    # ID mapping
    mapping: object                # matinee_ml.data.IdMapping

    # Popularity
    global_popularity: np.ndarray  # (n_items,) float32
    demo_popularity: dict          # {(age_group, gender): np.ndarray(n_items)}

    # Metadata
    genre_vocabulary: dict[str, int]
    blend_config: dict
    config: dict

    # Per-item serving features [log_pop, avg_rating, n_genres]
    item_features: np.ndarray       # (n_items, 3) float32

    # Movie metadata for evidence building (no pandas at serving time)
    movies_meta: dict               # {movie_id_str: {"title": str, "genres": list}}

    # Computed properties
    @property
    def n_items(self) -> int:
        return len(self.als_item_factors)

    @property
    def n_users(self) -> int:
        return self.mapping.n_users


def load_bundle(
    bundle_dir: str | Path,
    verify_checksums: bool = True,
    skip_encoder: bool | None = None,
) -> Bundle:
    """Load a pre-trained model bundle from *bundle_dir*.

    Parameters
    ----------
    bundle_dir       : path to artifact directory (e.g. ``ml/artifacts/v1``)
    verify_checksums : if True (default), compare SHA-256 checksums stored in
                       config.json against each file; raises RuntimeError on mismatch
    skip_encoder     : if True, skip loading encoder.onnx into RAM (~186 MB saving).
                       The encoder is not used in the hot recommendation path.
                       Defaults to the value of the ``ML_SKIP_ONNX`` env var.
    """
    if skip_encoder is None:
        skip_encoder = os.environ.get("ML_SKIP_ONNX", "").lower() in ("1", "true", "yes")
    bd = Path(bundle_dir)
    _check_required_files(bd)

    config = json.loads((bd / "config.json").read_text())
    _check_schema(config)
    if verify_checksums:
        _verify_checksums(bd, config)

    logger.info("Loading bundle v%s from %s …", config.get("bundle_version", "?"), bd)

    # --- ID mapping -------------------------------------------------------
    from matinee_ml.data.mapping import IdMapping
    mapping = IdMapping.load(bd / "id_mappings.json")

    # --- ALS item factors --------------------------------------------------
    als_item_factors = np.load(bd / "als_item_factors.npy")

    # --- LightGBM booster (must load BEFORE ONNX Runtime to avoid OpenMP conflict) --
    import lightgbm as lgb
    lgbm_booster = lgb.Booster(model_file=str(bd / "ranker.txt"))
    feature_names: list[str] = json.loads((bd / "feature_list.json").read_text())

    # --- Content index (FAISS + embeddings) --------------------------------
    import faiss as _faiss

    from matinee_ml.models.content import ContentIndex
    _faiss_index = _faiss.read_index(str(bd / "faiss.index"))
    _item_ids = np.load(bd / "item_ids.npy")
    _embs_raw = np.load(bd / "embeddings.npy")
    content_index = ContentIndex.__new__(ContentIndex)
    content_index._index = _faiss_index
    content_index._item_ids = _item_ids
    content_index._embeddings = _embs_raw
    embeddings = _embs_raw

    # --- ONNX encoder -------------------------------------------------------
    if skip_encoder:
        onnx_encoder = None
        logger.info("Skipping ONNX encoder (ML_SKIP_ONNX=true) — saves ~186 MB RSS")
    else:
        from matinee_ml.models.onnx_encoder import ONNXTextEncoder
        onnx_encoder = ONNXTextEncoder(bd / "encoder.onnx", bd / "tokenizer.json")

    # --- Popularity --------------------------------------------------------
    global_popularity = np.load(bd / "popularity.npy")
    demo_raw: dict = json.loads((bd / "demographic_popularity.json").read_text())
    demo_popularity = _parse_demo_popularity(demo_raw, mapping)

    # --- Metadata ---------------------------------------------------------
    genre_vocabulary: dict[str, int] = json.loads((bd / "genre_vocabulary.json").read_text())
    blend_config: dict = json.loads((bd / "blend_config.json").read_text())

    # --- Per-item features and movie metadata ----------------------------
    item_features = np.load(bd / "item_features.npy")
    movies_meta: dict = json.loads((bd / "movies_meta.json").read_text())

    logger.info(
        "Bundle loaded: %d items, %d users, %d features",
        mapping.n_items, mapping.n_users, len(feature_names),
    )

    return Bundle(
        content_index=content_index,
        embeddings=embeddings,
        als_item_factors=als_item_factors,
        lgbm_booster=lgbm_booster,
        feature_names=feature_names,
        onnx_encoder=onnx_encoder,
        mapping=mapping,
        global_popularity=global_popularity,
        demo_popularity=demo_popularity,
        genre_vocabulary=genre_vocabulary,
        blend_config=blend_config,
        config=config,
        item_features=item_features,
        movies_meta=movies_meta,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_required_files(bd: Path) -> None:
    missing = [f for f in REQUIRED_FILES if not (bd / f).exists()]
    # embeddings.npy is optional (falls back gracefully) but log a warning
    if missing:
        raise FileNotFoundError(
            f"Bundle at {bd} is missing required files: {missing}"
        )


def _check_schema(config: dict) -> None:
    sv = str(config.get("schema_version", ""))
    if sv != SCHEMA_VERSION:
        raise RuntimeError(
            f"Bundle schema_version={sv!r}; loader expects {SCHEMA_VERSION!r}. "
            "Re-export the bundle with the current code."
        )


def _verify_checksums(bd: Path, config: dict) -> None:
    recorded: dict[str, str] = config.get("checksums", {})
    if not recorded:
        logger.warning("config.json has no checksums — skipping integrity check")
        return
    errors: list[str] = []
    for fname, expected in recorded.items():
        fpath = bd / fname
        if not fpath.exists():
            continue
        actual = _file_sha256(fpath)
        if actual != expected:
            errors.append(f"  {fname}: expected {expected[:12]}… got {actual[:12]}…")
    if errors:
        raise RuntimeError("Bundle checksum mismatch:\n" + "\n".join(errors))


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_demo_popularity(
    demo_raw: dict,
    mapping,
) -> dict:
    """Convert {age_group|gender: {movie_id_str: score}} → {(ag, g): np.ndarray(n_items)}."""
    n = mapping.n_items
    result: dict = {}
    for cell_key, movie_scores in demo_raw.items():
        if "|" not in cell_key:
            continue
        age_group, gender = cell_key.split("|", 1)
        arr = np.zeros(n, dtype=np.float32)
        for mid_str, score in movie_scores.items():
            m_idx = mapping.movie_id2idx.get(int(mid_str))
            if m_idx is not None:
                arr[m_idx] = float(score)
        result[(age_group, gender)] = arr
    return result
