"""Popularity and demographic-popularity tables from warm-train only.

These tables are NEVER computed from cold-hold-out data or val/test data.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

# Minimum number of liked interactions for a film to have a valid popularity score.
# Films below this get a score of 0.
MIN_LIKED_COUNT = 5


def build_popularity_table(
    train_ratings: pd.DataFrame,
    movies: pd.DataFrame,
    liked_threshold: int = 4,
) -> pd.Series:
    """Return liked-count per movie (index = movie_id).

    Only warm-train ratings are used. Movies with 0 liked interactions are
    included with count=0.
    """
    liked = train_ratings[train_ratings["rating"] >= liked_threshold]
    counts = liked.groupby("movie_id").size()
    # Reindex to full catalogue so every movie_id has an entry
    all_ids = movies["movie_id"].unique()
    return counts.reindex(all_ids, fill_value=0).rename("pop_count")


def build_demographic_popularity(
    train_ratings: pd.DataFrame,
    warm_users: pd.DataFrame,
    movies: pd.DataFrame,
    liked_threshold: int = 4,
    min_group_size: int = 10,
) -> dict[tuple[str, str], pd.Series]:
    """Return liked-count per movie for each (age_group, gender) cell.

    Cells with fewer than `min_group_size` liked-interactions fall back to the
    global popularity table (not stored here; callers must do the fallback).

    Returns a dict mapping (age_group, gender) → Series(movie_id → liked_count).
    """
    merged = train_ratings.merge(
        warm_users[["user_id", "age_group", "gender"]], on="user_id", how="left"
    )
    liked = merged[merged["rating"] >= liked_threshold]
    all_ids = movies["movie_id"].unique()

    result: dict[tuple[str, str], pd.Series] = {}
    for (age_group, gender), grp in liked.groupby(["age_group", "gender"]):
        if len(grp) < min_group_size:
            continue
        counts = grp.groupby("movie_id").size().reindex(all_ids, fill_value=0)
        result[(str(age_group), str(gender))] = counts.rename("pop_count")

    return result


def save_popularity(pop: pd.Series, path: Path | str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    pop.to_json(p)


def load_popularity(path: Path | str) -> pd.Series:
    s = pd.read_json(Path(path), typ="series")
    s.index = s.index.astype(int)
    s.name = "pop_count"
    return s


def save_demographic_popularity(
    demo_pop: dict[tuple[str, str], pd.Series], path: Path | str
) -> None:
    """Serialise demographic popularity to JSON."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    serialisable = {
        f"{age}|{gender}": {str(k): int(v) for k, v in series.items()}
        for (age, gender), series in demo_pop.items()
    }
    p.write_text(json.dumps(serialisable, separators=(",", ":")))


def load_demographic_popularity(
    path: Path | str,
) -> dict[tuple[str, str], pd.Series]:
    raw = json.loads(Path(path).read_text())
    result = {}
    for key, counts in raw.items():
        age, gender = key.split("|", 1)
        s = pd.Series({int(k): v for k, v in counts.items()}, name="pop_count")
        result[(age, gender)] = s
    return result


def log_popularity_score(pop: pd.Series) -> pd.Series:
    """Log-normalised popularity score in [0, 1] (safe for items with 0 count)."""
    max_val = pop.max()
    if max_val <= 0:
        return pd.Series(0.0, index=pop.index)
    return np.log1p(pop) / np.log1p(max_val)
