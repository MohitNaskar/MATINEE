"""Content-based embeddings using sentence-transformers → FAISS index.

Training deps: sentence-transformers (pulls torch).
Serving deps:  onnxruntime, tokenizers, numpy (see Phase 7 for the ONNX export).

The FAISS index uses IndexFlatIP (exact inner-product search).
Since embeddings are L2-normalised, inner product == cosine similarity.
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "all-MiniLM-L6-v2"
DEFAULT_CACHE_DIR = Path("data/cache")


# ---------------------------------------------------------------------------
# Embedding builder (training-time only; uses sentence-transformers)
# ---------------------------------------------------------------------------

def _texts_hash(texts: list[str]) -> str:
    """SHA-256 of all texts joined — stable cache key."""
    h = hashlib.sha256()
    for t in texts:
        h.update(t.encode("utf-8"))
    return h.hexdigest()[:16]


def embed_texts(
    texts: list[str],
    model_name: str = DEFAULT_MODEL,
    cache_dir: Path | str | None = None,
    batch_size: int = 256,
    device: str = "cpu",
) -> np.ndarray:
    """Encode texts to L2-normalised float32 embeddings, with disk cache.

    Returns array of shape (len(texts), dim).
    """
    cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    safe_model = model_name.replace("/", "_").replace("-", "_")
    h = _texts_hash(texts)
    cache_path = cache_dir / f"emb_{safe_model}_{h}.npy"

    if cache_path.exists():
        logger.info("Loading cached embeddings from %s", cache_path)
        embs = np.load(cache_path)
        return embs

    logger.info("Encoding %d texts with %s …", len(texts), model_name)
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name, device=device)
    embs = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,  # L2-normalise in-place
    ).astype(np.float32)

    cache_dir.mkdir(parents=True, exist_ok=True)
    np.save(cache_path, embs)
    logger.info("Saved embeddings → %s  shape=%s", cache_path, embs.shape)
    return embs


# ---------------------------------------------------------------------------
# FAISS index
# ---------------------------------------------------------------------------

class ContentIndex:
    """FAISS inner-product index over L2-normalised item embeddings.

    Since embeddings are unit-norm, inner product == cosine similarity.
    IndexFlatIP is exact (brute-force); adequate for 3883 items.
    """

    def __init__(self, embeddings: np.ndarray, item_ids: np.ndarray) -> None:
        """
        embeddings: (n_items, dim) float32, already L2-normalised
        item_ids:   (n_items,) item indices in the same order as embeddings
        """
        import faiss

        embs = np.ascontiguousarray(embeddings, dtype=np.float32)
        dim = embs.shape[1]
        self._index = faiss.IndexFlatIP(dim)
        self._index.add(embs)
        self._item_ids = item_ids.copy()
        self._embeddings = embs   # kept for brute-force parity tests

    @property
    def n_items(self) -> int:
        return len(self._item_ids)

    @property
    def dim(self) -> int:
        return self._embeddings.shape[1]

    def query(self, vectors: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        """Return (scores, item_indices) for each query vector.

        vectors: (n_queries, dim) float32, should be L2-normalised
        Returns scores (n_queries, k) and item_ids (n_queries, k).
        """
        import faiss

        q = np.ascontiguousarray(vectors, dtype=np.float32)
        scores, positions = self._index.search(q, k)
        item_indices = self._item_ids[positions]
        return scores, item_indices

    def save(self, path: Path | str) -> None:
        import faiss

        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(p))
        np.save(str(p).replace(".faiss", "_item_ids.npy"), self._item_ids)
        np.save(str(p).replace(".faiss", "_embeddings.npy"), self._embeddings)

    @classmethod
    def load(cls, path: Path | str) -> "ContentIndex":
        import faiss

        p = Path(path)
        index = faiss.read_index(str(p))
        item_ids = np.load(str(p).replace(".faiss", "_item_ids.npy"))
        embeddings = np.load(str(p).replace(".faiss", "_embeddings.npy"))
        inst = cls.__new__(cls)
        inst._index = index
        inst._item_ids = item_ids
        inst._embeddings = embeddings
        return inst

    def brute_force_query(self, vectors: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        """Exact cosine search via numpy (for parity tests, not production)."""
        q = np.ascontiguousarray(vectors, dtype=np.float32)
        sims = q @ self._embeddings.T    # (n_queries, n_items)
        top_positions = np.argsort(sims, axis=1)[:, ::-1][:, :k]
        top_scores = np.take_along_axis(sims, top_positions, axis=1)
        top_items = self._item_ids[top_positions]
        return top_scores, top_items


# ---------------------------------------------------------------------------
# Content-based Ranker (uses ContentIndex)
# ---------------------------------------------------------------------------

class ContentRanker:
    """Ranker that scores items by cosine similarity to user's liked-film profile.

    User profile = mean L2-normalised embedding of their train-liked films.
    For users with no liked films, scores are 0.

    Serving (Phase 7): replace SentenceTransformer with ONNX encoder.
    """

    def __init__(
        self,
        embeddings: np.ndarray,         # (n_items, dim) float32, unit-norm
        user_profiles: np.ndarray,      # (n_users, dim) float32, unit-norm
    ) -> None:
        self._emb = embeddings           # pre-normalised
        self._profiles = user_profiles   # pre-normalised

    @classmethod
    def from_data(
        cls,
        embeddings: np.ndarray,
        train_df,
        mapping,
        liked_threshold: int = 4,
    ) -> "ContentRanker":
        n_users = mapping.n_users
        n_items = mapping.n_items
        dim = embeddings.shape[1]

        # Build user profiles = mean of liked film embeddings (vectorised)
        user_sum = np.zeros((n_users, dim), dtype=np.float64)
        user_count = np.zeros(n_users, dtype=np.int32)

        liked = train_df[train_df["rating"] >= liked_threshold].copy()
        liked["u_idx"] = liked["user_id"].map(mapping.user_id2idx)
        liked["m_idx"] = liked["movie_id"].map(mapping.movie_id2idx)
        liked = liked.dropna(subset=["u_idx", "m_idx"])
        u_indices = liked["u_idx"].to_numpy(dtype=np.int32)
        m_indices = liked["m_idx"].to_numpy(dtype=np.int32)

        np.add.at(user_sum, u_indices, embeddings[m_indices])
        np.add.at(user_count, u_indices, 1)

        user_profiles = np.zeros((n_users, dim), dtype=np.float32)
        active = user_count > 0
        user_profiles[active] = (user_sum[active] / user_count[active, None]).astype(np.float32)
        # L2-normalise
        norms = np.linalg.norm(user_profiles, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        user_profiles /= norms

        return cls(embeddings.astype(np.float32), user_profiles)

    def score_all(self, user_idx: int) -> np.ndarray:
        # Cosine similarity = dot product (both are unit-norm)
        return self._emb @ self._profiles[user_idx]
