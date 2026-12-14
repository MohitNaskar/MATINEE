#!/usr/bin/env python
"""Seed demo users for local development.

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

# ---------------------------------------------------------------------------
# Additional demo users — varied taste profiles for testing recommendations
# ---------------------------------------------------------------------------

EXTRA_USERS = [
    {
        "display_name": "Alice Chen",
        "username": "alice_chen",
        "email": "alice@matinee.dev",
        "password": "DemoPass1!",
        "profile": {
            "age_group": "25_34",
            "gender": "female",
            "occupation": "academic/educator",
            "genres": ["Drama", "Thriller", "Crime"],
            "description": "Drama and thriller enthusiast.",
        },
        "favourites": [527, 318, 593],   # Schindler's List, Shawshank, Silence of the Lambs
        "ratings": [
            (527, 5),   # Schindler's List
            (318, 5),   # Shawshank Redemption
            (593, 5),   # Silence of the Lambs
            (50,  5),   # Usual Suspects
            (858, 4),   # The Godfather
            (296, 4),   # Pulp Fiction
            (2762, 4),  # Sixth Sense
        ],
    },
    {
        "display_name": "Marcus Webb",
        "username": "marcus_webb",
        "email": "marcus@matinee.dev",
        "password": "DemoPass1!",
        "profile": {
            "age_group": "18_24",
            "gender": "male",
            "occupation": "college/grad student",
            "genres": ["Action", "Sci-Fi", "Adventure"],
            "description": "Big fan of action and sci-fi blockbusters.",
        },
        "favourites": [2571, 589, 1198],  # Matrix, T2, Raiders
        "ratings": [
            (2571, 5),  # The Matrix
            (589,  5),  # Terminator 2
            (1198, 5),  # Raiders
            (1270, 4),  # Back to the Future
            (780,  4),  # Independence Day
            (1097, 4),  # E.T.
            (260,  5),  # Star Wars IV
            (1196, 5),  # Star Wars V
        ],
    },
    {
        "display_name": "Elena Russo",
        "username": "elena_russo",
        "email": "elena@matinee.dev",
        "password": "DemoPass1!",
        "profile": {
            "age_group": "35_44",
            "gender": "female",
            "occupation": "artist",
            "genres": ["Romance", "Comedy", "Drama"],
            "description": "Loves romantic comedies and feel-good films.",
        },
        "favourites": [1265, 2396, 2858],  # Groundhog Day, Shakespeare in Love, American Beauty
        "ratings": [
            (1265, 5),  # Groundhog Day
            (2396, 5),  # Shakespeare in Love
            (2858, 5),  # American Beauty
            (1,    4),  # Toy Story
            (3114, 4),  # Toy Story 2
            (2028, 4),  # Saving Private Ryan
            (1097, 5),  # E.T.
        ],
    },
    {
        "display_name": "David Park",
        "username": "david_park",
        "email": "david@matinee.dev",
        "password": "DemoPass1!",
        "profile": {
            "age_group": "45_49",
            "gender": "male",
            "occupation": "executive/managerial",
            "genres": ["Crime", "Drama", "Thriller"],
            "description": "Classic crime and drama films from the 70s–90s.",
        },
        "favourites": [858, 1221, 50],  # Godfather, Godfather II, Usual Suspects
        "ratings": [
            (858,  5),  # The Godfather
            (1221, 5),  # The Godfather Part II
            (50,   5),  # The Usual Suspects
            (296,  5),  # Pulp Fiction
            (593,  4),  # Silence of the Lambs
            (527,  4),  # Schindler's List
            (1617, 4),  # L.A. Confidential
        ],
    },
]


def _ensure_movie(db, movie_id: int):
    """Skip if the movie isn't in the DB (ratings on unknown movies would fail FK)."""
    return db.get(Movie, movie_id) is not None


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

            profile = Profile(
                user_id=user.id,
                age_group="25_34",
                gender="prefer_not_to_say",
                occupation="programmer",
                genres=["Sci-Fi", "Thriller", "Drama", "Action"],
                description="Built-in demo account. Rate films to see recommendations change.",
            )
            db.add(profile)

            for mid in [2571, 296, 1270]:
                db.add(ProfileFavourite(user_id=user.id, movie_id=mid))

            for movie_id, value in SAMPLE_RATINGS:
                db.add(Rating(user_id=user.id, movie_id=movie_id, value=value))

            db.commit()
            print(f"Created demo user: {DEMO_EMAIL} / {DEMO_PASSWORD}")

        # Create extra demo users
        for u_data in EXTRA_USERS:
            existing = db.scalar(select(User).where(User.email == u_data["email"]))
            if existing is not None:
                print(f"Already exists: {u_data['email']}")
                continue

            user = User(
                display_name=u_data["display_name"],
                username=u_data["username"],
                email=u_data["email"],
                password_hash=hash_password(u_data["password"]),
                profile_complete=True,
            )
            db.add(user)
            db.flush()

            p = u_data["profile"]
            db.add(Profile(
                user_id=user.id,
                age_group=p["age_group"],
                gender=p["gender"],
                occupation=p["occupation"],
                genres=p["genres"],
                description=p["description"],
            ))

            for mid in u_data["favourites"]:
                if _ensure_movie(db, mid):
                    db.add(ProfileFavourite(user_id=user.id, movie_id=mid))

            for movie_id, value in u_data["ratings"]:
                if _ensure_movie(db, movie_id):
                    db.add(Rating(user_id=user.id, movie_id=movie_id, value=value))

            db.commit()
            print(f"Created: {u_data['display_name']} — {u_data['email']} / {u_data['password']}")

    finally:
        db.close()


if __name__ == "__main__":
    seed()
