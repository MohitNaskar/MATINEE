"""Export the backend movies table to a parquet file for ML use.

Usage:
    python scripts/export_movies.py [--output data/processed/movies_enriched.parquet]

Reads the backend SQLite/Postgres database (DATABASE_URL env var or dev.db default).
Exports: id, title, year, genres, plot, poster_path.
Falls back to ML-1M title+genres only if DB has no plot/poster data (logs coverage).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Allow running from ml/ root: resolve package path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd


def _load_from_db(db_url: str) -> pd.DataFrame:
    from sqlalchemy import create_engine, text

    engine = create_engine(db_url)
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT id, title, year, genres, plot, poster_path FROM movies")
        ).fetchall()
    if not rows:
        return pd.DataFrame(columns=["movie_id", "title", "year", "genres", "plot", "poster_path"])

    records = []
    for row in rows:
        records.append(
            {
                "movie_id": row[0],
                "title": row[1],
                "year": row[2],
                "genres": row[3] if isinstance(row[3], list) else (row[3] or "").split(","),
                "plot": row[4] or "",
                "poster_path": row[5] or "",
            }
        )
    return pd.DataFrame(records)


def _load_from_ml1m() -> pd.DataFrame:
    from matinee_ml.data import load_ml1m

    _, movies, _ = load_ml1m()
    movies = movies.rename(columns={"movie_id": "movie_id"}).copy()
    movies["plot"] = ""
    movies["poster_path"] = ""
    return movies[["movie_id", "title", "year", "genres", "plot", "poster_path"]]


def main() -> None:
    parser = argparse.ArgumentParser(description="Export enriched movies to parquet")
    parser.add_argument(
        "--output",
        default="data/processed/movies_enriched.parquet",
        help="Output parquet path (relative to ml/ root)",
    )
    parser.add_argument(
        "--db-url",
        default=os.environ.get("DATABASE_URL", "sqlite:///./backend/dev.db"),
        help="SQLAlchemy connection string for the backend DB",
    )
    args = parser.parse_args()

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parents[1] / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Try DB first
    try:
        df = _load_from_db(args.db_url)
        if df.empty:
            raise ValueError("DB returned no rows")
    except Exception as exc:
        print(f"[warn] DB load failed ({exc}); falling back to ML-1M only.")
        df = _load_from_ml1m()

    total = len(df)
    with_plot = (df["plot"].str.strip() != "").sum()
    with_poster = (df["poster_path"].str.strip() != "").sum()

    print(f"Movies exported : {total:,}")
    print(f"  with plot     : {with_plot:,}  ({with_plot / total * 100:.1f}%)")
    print(f"  with poster   : {with_poster:,}  ({with_poster / total * 100:.1f}%)")

    if with_plot == 0:
        print("[warn] No plot text available. Content embeddings will use title+genres only.")
        print("       Run backend/scripts/seed_movies.py with TMDB to enrich plots.")

    df.to_parquet(out_path, index=False)
    print(f"Saved → {out_path}")


if __name__ == "__main__":
    main()
