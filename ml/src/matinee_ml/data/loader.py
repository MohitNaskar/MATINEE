"""Data loading, ID mapping, and splits for the Matinée ML pipeline.

This module mirrors `backend/data.py` (the source of truth). Keep them in sync:
see docs/decisions.md#D-01 for the synchronisation policy.
"""
from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Official ML-1M lookup tables (mirror of backend/data.py)
# ---------------------------------------------------------------------------

URL = "https://files.grouplens.org/datasets/movielens/ml-1m.zip"

AGE_BUCKETS: dict[int, str] = {
    1: "Under 18", 18: "18-24", 25: "25-34", 35: "35-44",
    45: "45-49", 50: "50-55", 56: "56+",
}

OCCUPATIONS: dict[int, str] = {
    0: "other", 1: "academic/educator", 2: "artist", 3: "clerical/admin",
    4: "college/grad student", 5: "customer service", 6: "doctor/health care",
    7: "executive/managerial", 8: "farmer", 9: "homemaker", 10: "K-12 student",
    11: "lawyer", 12: "programmer", 13: "retired", 14: "sales/marketing",
    15: "scientist", 16: "self-employed", 17: "technician/engineer",
    18: "tradesman/craftsman", 19: "unemployed", 20: "writer",
}

# Default data directory: resolve from env var or assume sibling of this file
_DEFAULT_DATA_DIR = Path(
    os.environ.get("ML_DATA_DIR", Path(__file__).resolve().parents[4] / "backend" / "data")
)
_RAW_DIR = _DEFAULT_DATA_DIR / "ml-1m"


def download_ml1m(force: bool = False, data_dir: Path | None = None) -> Path:
    """Download and extract ml-1m into *data_dir*/ml-1m (skips if already there)."""
    import requests

    raw = (data_dir or _DEFAULT_DATA_DIR) / "ml-1m"
    if raw.exists() and not force:
        return raw
    raw.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(URL, timeout=120)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        zf.extractall(raw.parent)
    return raw


def load_ml1m(data_dir: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (users, movies, ratings) DataFrames.

    Mirrors backend/data.py::load_ml1m. See docs/decisions.md#D-01.
    """
    d = download_ml1m(data_dir=data_dir)
    read_kw = dict(sep="::", engine="python", encoding="latin-1", header=None)

    users = pd.read_csv(
        d / "users.dat", **read_kw,
        names=["user_id", "gender", "age", "occupation", "zip"],
    )
    users["age_group"] = users["age"].map(AGE_BUCKETS)
    users["occupation_name"] = users["occupation"].map(OCCUPATIONS)

    movies = pd.read_csv(
        d / "movies.dat", **read_kw,
        names=["movie_id", "title_raw", "genres_raw"],
    )
    extracted = movies["title_raw"].str.extract(r"^(.*)\s\((\d{4})\)\s*$")
    movies["title"] = extracted[0].fillna(movies["title_raw"])
    movies["year"] = pd.to_numeric(extracted[1], errors="coerce")
    movies["genres"] = movies["genres_raw"].str.split("|")

    ratings = pd.read_csv(
        d / "ratings.dat", **read_kw,
        names=["user_id", "movie_id", "rating", "timestamp"],
    )
    ratings["datetime"] = pd.to_datetime(ratings["timestamp"], unit="s")
    return users, movies, ratings
