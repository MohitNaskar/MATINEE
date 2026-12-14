"""Contiguous ID mappings (user_id / movie_id → index) and serialisation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass
class IdMapping:
    """Bidirectional mapping between original ML-1M IDs and contiguous indices."""

    user_id2idx: dict[int, int]
    idx2user_id: dict[int, int]
    movie_id2idx: dict[int, int]
    idx2movie_id: dict[int, int]

    @property
    def n_users(self) -> int:
        return len(self.user_id2idx)

    @property
    def n_items(self) -> int:
        return len(self.movie_id2idx)

    def save(self, path: Path | str) -> None:
        """Serialise to JSON (string keys required by JSON spec)."""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "user_id2idx": {str(k): v for k, v in self.user_id2idx.items()},
            "movie_id2idx": {str(k): v for k, v in self.movie_id2idx.items()},
        }
        p.write_text(json.dumps(payload, separators=(",", ":")))

    @classmethod
    def load(cls, path: Path | str) -> "IdMapping":
        payload = json.loads(Path(path).read_text())
        u2i = {int(k): v for k, v in payload["user_id2idx"].items()}
        m2i = {int(k): v for k, v in payload["movie_id2idx"].items()}
        return cls(
            user_id2idx=u2i,
            idx2user_id={v: k for k, v in u2i.items()},
            movie_id2idx=m2i,
            idx2movie_id={v: k for k, v in m2i.items()},
        )


def build_id_mapping(
    users: pd.DataFrame,
    movies: pd.DataFrame,
) -> IdMapping:
    """Build contiguous 0-based index mapping from sorted original IDs."""
    # Sort to make mapping deterministic regardless of DataFrame order
    sorted_uids = sorted(users["user_id"].unique())
    sorted_mids = sorted(movies["movie_id"].unique())
    u2i = {uid: i for i, uid in enumerate(sorted_uids)}
    m2i = {mid: i for i, mid in enumerate(sorted_mids)}
    return IdMapping(
        user_id2idx=u2i,
        idx2user_id={v: k for k, v in u2i.items()},
        movie_id2idx=m2i,
        idx2movie_id={v: k for k, v in m2i.items()},
    )


def ratings_to_indices(
    ratings: pd.DataFrame,
    mapping: IdMapping,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (user_indices, item_indices, rating_values) as int32/float32 arrays."""
    u = ratings["user_id"].map(mapping.user_id2idx).to_numpy(dtype=np.int32)
    i = ratings["movie_id"].map(mapping.movie_id2idx).to_numpy(dtype=np.int32)
    r = ratings["rating"].to_numpy(dtype=np.float32)
    return u, i, r
