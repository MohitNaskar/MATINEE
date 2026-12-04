#!/usr/bin/env python
"""Seed a demo user for local development.

Refuses to run unless ENV=dev (default) to prevent accidents in staging/prod.
Usage:
    python scripts/dev_data.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ENV = os.environ.get("ENV", "dev")
if ENV != "dev":
    sys.exit(f"ERROR: ENV={ENV!r} — refusing to seed. Only runs when ENV=dev.")

from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Movie, Profile, ProfileFavourite, Rating, User
from app.security import hash_password

DEMO_EMAIL = "demo@matinee.dev"
DEMO_USERNAME = "demo_user"
DEMO_PASSWORD = "DemoPass1!"

SAMPLE_MOVIES = [
    {"id": 1,    "title": "Toy Story",                 "year": 1995, "genres": ["Animation", "Children's", "Comedy"]},
    {"id": 296,  "title": "Pulp Fiction",               "year": 1994, "genres": ["Crime", "Drama"]},
    {"id": 589,  "title": "Terminator 2: Judgment Day", "year": 1991, "genres": ["Action", "Sci-Fi"]},
    {"id": 2571, "title": "The Matrix",                 "year": 1999, "genres": ["Action", "Sci-Fi", "Thriller"]},
    {"id": 1270, "title": "Back to the Future",         "year": 1985, "genres": ["Comedy", "Sci-Fi"]},
    {"id": 1198, "title": "Raiders of the Lost Ark",    "year": 1981, "genres": ["Action", "Adventure"]},
]

SAMPLE_RATINGS = [
    (1, 5), (296, 5), (589, 4), (2571, 5), (1270, 4), (1198, 4),
]


def seed():
    db = SessionLocal()
    try:
        # Ensure sample movies exist
        for m_data in SAMPLE_MOVIES:
            if db.get(Movie, m_data["id"]) is None:
                db.add(Movie(**m_data))
        db.flush()

        # Create demo user (or skip if exists)
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if user is not None:
            print(f"Demo user already exists: {DEMO_EMAIL}")
        else:
            user = User(
                display_name="Demo User",
                username=DEMO_USERNAME,
                email=DEMO_EMAIL,
                password_hash=hash_password(DEMO_PASSWORD),
                profile_complete=True,
            )
            db.add(user)
            db.flush()

            # Profile
            profile = Profile(
                user_id=user.id,
                age_group="25_34",
                gender="prefer_not_to_say",
                occupation="programmer",
                genres=["Sci-Fi", "Thriller", "Drama", "Action"],
                description="Built-in demo account. Rate films to see recommendations change.",
            )
            db.add(profile)

            # Favourites
            for mid in [2571, 296, 1270]:
                db.add(ProfileFavourite(user_id=user.id, movie_id=mid))

            # Ratings
            for movie_id, value in SAMPLE_RATINGS:
                db.add(Rating(user_id=user.id, movie_id=movie_id, value=value))

            db.commit()
            print(f"Created demo user: {DEMO_EMAIL} / {DEMO_PASSWORD}")

    finally:
        db.close()


if __name__ == "__main__":
    seed()
