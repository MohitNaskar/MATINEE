"""Idempotent movie seed: loads MovieLens 1M via load_ml1m() and upserts into the movies table.

Run from backend/:
    python -m scripts.seed_movies

Runs twice with no duplicates (upsert). Prints inserted and updated counts.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running as `python -m scripts.seed_movies` from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import SessionLocal, engine
from app.db.base import Base
from app.models import Movie  # noqa: F401 — registers all mappers

# Import load_ml1m from the sibling data.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from data import load_ml1m  # noqa: E402


BATCH_SIZE = 1000


def seed_movies() -> None:
    _, movies_df, _ = load_ml1m()

    # Ensure tables exist (safe on an already-migrated DB).
    Base.metadata.create_all(bind=engine)

    inserted = 0
    updated = 0

    with SessionLocal() as session:
        rows = movies_df[["movie_id", "title", "year", "genres"]].to_dict("records")

        for batch_start in range(0, len(rows), BATCH_SIZE):
            batch = rows[batch_start : batch_start + BATCH_SIZE]
            for row in batch:
                movie_id: int = int(row["movie_id"])
                title: str = str(row["title"])
                year = None if row["year"] != row["year"] else int(row["year"])  # NaN check
                genres: list[str] = row["genres"] if isinstance(row["genres"], list) else []

                existing = session.get(Movie, movie_id)
                if existing is None:
                    session.add(Movie(
                        id=movie_id,
                        title=title,
                        year=year,
                        genres=genres,
                    ))
                    inserted += 1
                else:
                    changed = False
                    if existing.title != title:
                        existing.title = title
                        changed = True
                    if existing.year != year:
                        existing.year = year
                        changed = True
                    if existing.genres != genres:
                        existing.genres = genres
                        changed = True
                    if changed:
                        updated += 1

            session.commit()
            print(f"  batch {batch_start // BATCH_SIZE + 1}: "
                  f"{min(batch_start + BATCH_SIZE, len(rows))}/{len(rows)} rows processed")

    print(f"\nDone. inserted={inserted}  updated={updated}  total={inserted + updated}")


if __name__ == "__main__":
    seed_movies()
