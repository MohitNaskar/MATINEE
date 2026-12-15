"""Seed the production Neon database with movies + demo users.

Run from backend/ with the Neon DATABASE_URL set:
    DATABASE_URL="postgresql://..." python -m scripts.seed_production

Safe to re-run — movies and users are upserted (not duplicated).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import Movie, Profile, User  # noqa: F401 — registers mappers
from app.models.profile_favourite import ProfileFavourite
from app.models.rating import Rating
from app.security import hash_password

PARQUET = Path(__file__).resolve().parents[2] / "ml" / "data" / "processed" / "movies_enriched.parquet"
BATCH = 500


# ---------------------------------------------------------------------------
# Movies
# ---------------------------------------------------------------------------

def _clean_genres(raw) -> list[str]:
    import numpy as np
    if isinstance(raw, (list, np.ndarray)):
        result = []
        for item in raw:
            # Items look like '["Animation"', ' "Children\'s"', ' "Comedy"]'
            # Strip the JSON-array bracket artefacts left by the TMDB enrichment step.
            s = str(item).strip().lstrip('["').rstrip('"]').strip('"').strip("'").strip()
            if s:
                result.append(s)
        return result
    if isinstance(raw, str):
        try:
            import json as _j
            return _j.loads(raw)
        except Exception:
            return [g.strip() for g in raw.split("|") if g.strip()]
    return []


def seed_movies() -> None:
    if not PARQUET.exists():
        print(f"ERROR: {PARQUET} not found — run from the repo root with the ML data present.")
        sys.exit(1)

    df = pd.read_parquet(PARQUET)
    print(f"Seeding {len(df)} movies …")

    rows = []
    for _, row in df.iterrows():
        rows.append({
            "id":          int(row["movie_id"]),
            "title":       str(row["title"]),
            "year":        int(row["year"]) if pd.notna(row.get("year")) else None,
            "genres":      _clean_genres(row.get("genres")),
            "plot":        str(row["plot"]) if pd.notna(row.get("plot")) and row.get("plot") else None,
            "poster_path": str(row["poster_path"]) if pd.notna(row.get("poster_path")) and row.get("poster_path") else None,
        })

    with engine.connect() as conn:
        for i in range(0, len(rows), BATCH):
            batch = rows[i : i + BATCH]
            stmt = pg_insert(Movie.__table__).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "title":       stmt.excluded.title,
                    "year":        stmt.excluded.year,
                    "genres":      stmt.excluded.genres,
                    "plot":        stmt.excluded.plot,
                    "poster_path": stmt.excluded.poster_path,
                },
            )
            conn.execute(stmt)
            conn.commit()
            print(f"  movies {i + 1}–{min(i + BATCH, len(rows))} / {len(rows)}")

    print("Movies done.")


# ---------------------------------------------------------------------------
# Demo users
# ---------------------------------------------------------------------------

DEMO_USERS = [
    {
        "email": "alice@example.com",
        "username": "alice_chen",
        "display_name": "Alice Chen",
        "password": "DemoPass1!",
        "profile": {"age_group": "25_34", "gender": "female"},
        "favourites": [1, 318, 260],  # Toy Story, Shawshank, Star Wars
        "ratings": [(1, 5), (318, 5), (260, 5), (296, 4), (593, 4), (356, 4), (480, 3)],
    },
    {
        "email": "marcus@example.com",
        "username": "marcus_webb",
        "display_name": "Marcus Webb",
        "password": "DemoPass1!",
        "profile": {"age_group": "35_44", "gender": "male"},
        "favourites": [2571, 1196, 858],  # Matrix, Empire Strikes Back, Godfather
        "ratings": [(2571, 5), (1196, 5), (858, 5), (1210, 4), (1198, 4), (50, 4), (527, 3)],
    },
    {
        "email": "elena@example.com",
        "username": "elena_russo",
        "display_name": "Elena Russo",
        "password": "DemoPass1!",
        "profile": {"age_group": "18_24", "gender": "female"},
        "favourites": [2, 10, 34],  # Jumanji, GoldenEye, Babe
        "ratings": [(2, 4), (10, 4), (34, 4), (110, 5), (1, 4), (150, 3), (153, 4)],
    },
    {
        "email": "david@example.com",
        "username": "david_park",
        "display_name": "David Park",
        "password": "DemoPass1!",
        "profile": {"age_group": "25_34", "gender": "male"},
        "favourites": [589, 1270, 457],  # Terminator 2, Back to Future, Schindler's List
        "ratings": [(589, 5), (1270, 5), (457, 4), (380, 4), (592, 4), (364, 3), (367, 4)],
    },
]


def seed_users() -> None:
    db = SessionLocal()
    try:
        for u in DEMO_USERS:
            existing = db.scalar(select(User).where(User.email == u["email"]))
            if existing:
                print(f"  {u['email']} already exists — skipping")
                continue

            user = User(
                email=u["email"],
                username=u["username"],
                display_name=u["display_name"],
                password_hash=hash_password(u["password"]),
                profile_complete=True,
            )
            db.add(user)
            db.flush()

            profile = Profile(
                user_id=user.id,
                age_group=u["profile"]["age_group"],
                gender=u["profile"]["gender"],
            )
            db.add(profile)

            for movie_id in u["favourites"]:
                movie = db.get(Movie, movie_id)
                if movie:
                    db.add(ProfileFavourite(user_id=user.id, movie_id=movie_id))

            for movie_id, value in u["ratings"]:
                movie = db.get(Movie, movie_id)
                if movie:
                    db.add(Rating(user_id=user.id, movie_id=movie_id, value=value))

            db.commit()
            print(f"  Created {u['display_name']} ({u['email']})")

    finally:
        db.close()

    print("Users done.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Seeding movies ===")
    seed_movies()
    print()
    print("=== Seeding demo users ===")
    seed_users()
    print()
    print("All done. Demo password for all users: DemoPass1!")
