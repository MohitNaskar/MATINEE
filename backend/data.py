"""
Download, load and split MovieLens 1M.

Usage:
    python ml1m_data.py          # downloads (if needed) and prints a summary
or:
    from ml1m_data import load_ml1m, temporal_split
"""
import io
import os
import zipfile
from pathlib import Path

import pandas as pd
import requests

URL = "https://files.grouplens.org/datasets/movielens/ml-1m.zip"
# Uses the existing `data` folder next to this script. To point somewhere else,
# set the ML_DATA_DIR environment variable to that folder's path.
DATA_DIR = Path(os.environ.get("ML_DATA_DIR", Path(__file__).resolve().parent / "data"))
RAW_DIR = DATA_DIR / "ml-1m"

# Official codes from the ml-1m README
AGE_BUCKETS = {
    1: "Under 18", 18: "18-24", 25: "25-34", 35: "35-44",
    45: "45-49", 50: "50-55", 56: "56+",
}
OCCUPATIONS = {
    0: "other", 1: "academic/educator", 2: "artist", 3: "clerical/admin",
    4: "college/grad student", 5: "customer service", 6: "doctor/health care",
    7: "executive/managerial", 8: "farmer", 9: "homemaker", 10: "K-12 student",
    11: "lawyer", 12: "programmer", 13: "retired", 14: "sales/marketing",
    15: "scientist", 16: "self-employed", 17: "technician/engineer",
    18: "tradesman/craftsman", 19: "unemployed", 20: "writer",
}


def download_ml1m(force: bool = False) -> Path:
    """Download and extract ml-1m into ./data/ml-1m."""
    if RAW_DIR.exists() and not force:
        return RAW_DIR
    DATA_DIR.mkdir(exist_ok=True)
    print(f"Downloading {URL} ...")
    resp = requests.get(URL, timeout=120)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        zf.extractall(DATA_DIR)
    print(f"Extracted to {RAW_DIR}")
    return RAW_DIR


def load_ml1m():
    """Return (users, movies, ratings) DataFrames."""
    d = download_ml1m()
    read = dict(sep="::", engine="python", encoding="latin-1", header=None)

    users = pd.read_csv(
        d / "users.dat", **read,
        names=["user_id", "gender", "age", "occupation", "zip"],
    )
    users["age_group"] = users["age"].map(AGE_BUCKETS)
    users["occupation_name"] = users["occupation"].map(OCCUPATIONS)

    movies = pd.read_csv(
        d / "movies.dat", **read, names=["movie_id", "title_raw", "genres_raw"],
    )
    # "Toy Story (1995)" -> title="Toy Story", year=1995
    extracted = movies["title_raw"].str.extract(r"^(.*)\s\((\d{4})\)\s*$")
    movies["title"] = extracted[0].fillna(movies["title_raw"])
    movies["year"] = pd.to_numeric(extracted[1], errors="coerce")
    movies["genres"] = movies["genres_raw"].str.split("|")

    ratings = pd.read_csv(
        d / "ratings.dat", **read,
        names=["user_id", "movie_id", "rating", "timestamp"],
    )
    ratings["datetime"] = pd.to_datetime(ratings["timestamp"], unit="s")
    return users, movies, ratings


def temporal_split(ratings: pd.DataFrame, val_frac=0.1, test_frac=0.1):
    """
    Per-user chronological split: each user's oldest interactions go to train,
    newest to test. Avoids the leakage you get from random splitting.
    """
    ratings = ratings.sort_values(["user_id", "timestamp"]).copy()
    ratings["rank_pct"] = ratings.groupby("user_id").cumcount() / \
        ratings.groupby("user_id")["movie_id"].transform("count")

    train = ratings[ratings["rank_pct"] < 1 - val_frac - test_frac]
    val = ratings[(ratings["rank_pct"] >= 1 - val_frac - test_frac)
                  & (ratings["rank_pct"] < 1 - test_frac)]
    test = ratings[ratings["rank_pct"] >= 1 - test_frac]
    drop = ["rank_pct"]
    return train.drop(columns=drop), val.drop(columns=drop), test.drop(columns=drop)


if __name__ == "__main__":
    users, movies, ratings = load_ml1m()
    print(f"users:   {len(users):,}")
    print(f"movies:  {len(movies):,}")
    print(f"ratings: {len(ratings):,}")
    print(f"sparsity: {1 - len(ratings) / (len(users) * len(movies)):.4f}")
    print("\nAge groups:\n", users["age_group"].value_counts().to_string())
    print("\nSample movies:\n", movies[["movie_id", "title", "year", "genres"]].head())

    train, val, test = temporal_split(ratings)
    print(f"\nsplit -> train {len(train):,} | val {len(val):,} | test {len(test):,}")