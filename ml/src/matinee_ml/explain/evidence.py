"""Structured evidence for recommendation explanations.

Evidence captures *why* a movie was recommended — which signal dominated,
which user seed movie anchors the recommendation, and what genres are shared.
All fields come from actual model outputs; nothing is invented.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Evidence:
    """Structured explanation evidence for one recommended item.

    Fields
    ------
    recommended_movie     : title of the recommended film
    recommended_movie_id  : internal item index
    dominant_signal       : "content" | "als" | "both" | "popularity"
    anchor_movie          : title of the user's seed movie most similar to this one
    anchor_movie_id       : item index of the anchor (None if no seeds)
    shared_genres         : genres the recommendation shares with the anchor
    similarity            : content similarity score (0–1) between rec and anchor
    score_percentile      : recommendation rank within candidate list, 0–100
    """

    recommended_movie: str
    recommended_movie_id: int
    dominant_signal: str         # "content" | "als" | "both" | "popularity"
    anchor_movie: str = ""
    anchor_movie_id: int | None = None
    shared_genres: list[str] = field(default_factory=list)
    similarity: float = 0.0
    score_percentile: int = 0    # 0–100; higher = better ranked


def build_evidence(
    rec_item_idx: int,
    als_score: float,
    content_score: float,
    score_percentile: int,
    movies_df,          # DataFrame with columns: movie_id, title, genres (list)
    mapping,            # IdMapping with idx2movie_id
    seed_item_indices: list[int] | None = None,
    embeddings: "np.ndarray | None" = None,  # (n_items, d) L2-normalised
) -> Evidence:
    """Build an Evidence instance for one recommended item.

    Parameters
    ----------
    rec_item_idx      : item index of the recommendation
    als_score         : raw ALS score for this item
    content_score     : raw content similarity score for this item
    score_percentile  : 0-100 rank among the user's candidates
    movies_df         : movies table (must have movie_id, title, genres columns)
    mapping           : IdMapping (idx2movie_id, movie_id2idx)
    seed_item_indices : item indices of the user's seed/liked movies
    embeddings        : pre-normalised content embeddings for anchor search
    """
    import numpy as np

    # Look up the recommended movie
    rec_movie_id = mapping.idx2movie_id[rec_item_idx]
    rec_row = movies_df[movies_df["movie_id"] == rec_movie_id]
    if rec_row.empty:
        rec_title = f"Movie {rec_movie_id}"
        rec_genres: list[str] = []
    else:
        rec_title = str(rec_row.iloc[0]["title"])
        raw = rec_row.iloc[0].get("genres", [])
        rec_genres = list(raw) if hasattr(raw, "__iter__") and not isinstance(raw, str) else []

    # Determine dominant signal
    als_active = als_score > 0.0
    cont_active = content_score > 0.0
    if als_active and cont_active:
        dominant_signal = "both"
    elif als_active:
        dominant_signal = "als"
    elif cont_active:
        dominant_signal = "content"
    else:
        dominant_signal = "popularity"

    # Find anchor: seed movie with highest content similarity to recommendation
    anchor_movie = ""
    anchor_movie_id: int | None = None
    shared_genres: list[str] = []
    similarity = 0.0

    if seed_item_indices and embeddings is not None and len(seed_item_indices) > 0:
        rec_emb = embeddings[rec_item_idx]      # (d,)
        seed_arr = np.array(seed_item_indices, dtype=np.int32)
        seed_embs = embeddings[seed_arr]        # (k, d)
        sims = seed_embs @ rec_emb              # (k,) — both L2-normalised
        best_k = int(np.argmax(sims))
        similarity = float(sims[best_k])
        anchor_idx = seed_item_indices[best_k]
        anchor_movie_id_raw = mapping.idx2movie_id[anchor_idx]
        anchor_row = movies_df[movies_df["movie_id"] == anchor_movie_id_raw]
        if not anchor_row.empty:
            anchor_movie = str(anchor_row.iloc[0]["title"])
            anchor_movie_id = anchor_movie_id_raw
            raw_anchor = anchor_row.iloc[0].get("genres", [])
            anchor_genres = (
                list(raw_anchor)
                if hasattr(raw_anchor, "__iter__") and not isinstance(raw_anchor, str)
                else []
            )
            shared_genres = sorted(set(rec_genres) & set(anchor_genres))

    return Evidence(
        recommended_movie=rec_title,
        recommended_movie_id=rec_item_idx,
        dominant_signal=dominant_signal,
        anchor_movie=anchor_movie,
        anchor_movie_id=anchor_movie_id,
        shared_genres=shared_genres,
        similarity=similarity,
        score_percentile=score_percentile,
    )


def scores_to_percentiles(scores: "np.ndarray") -> "np.ndarray":
    """Convert an array of raw scores to integer percentiles (0–100).

    Uses rank-based percentile within the given score array so the mapping
    is monotonic and independent of score scale.

    Returns an int32 array of the same length.
    """
    import numpy as np

    n = len(scores)
    if n == 0:
        return np.empty(0, dtype=np.int32)
    # Rank in ascending order → higher score → higher percentile
    order = np.argsort(scores)
    percentiles = np.empty(n, dtype=np.int32)
    for rank, idx in enumerate(order):
        percentiles[idx] = int(rank * 100 / max(n - 1, 1))
    return percentiles
