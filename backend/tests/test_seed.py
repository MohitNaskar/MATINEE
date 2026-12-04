"""Seed script idempotency tests (uses in-memory SQLite)."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.db.base import Base
from app.models import Movie  # noqa: F401
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker


def _make_fake_load_ml1m():
    import pandas as pd
    movies_df = pd.DataFrame({
        "movie_id": [1, 2, 3],
        "title": ["Toy Story", "GoldenEye", "Four Rooms"],
        "year": [1995, 1995, 1995],
        "genres": [["Animation", "Children's"], ["Action"], ["Thriller"]],
    })
    users_df = pd.DataFrame()
    ratings_df = pd.DataFrame()
    return users_df, movies_df, ratings_df


@pytest.fixture
def seed_engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False})
    from sqlalchemy import event
    @event.listens_for(eng, "connect")
    def set_pragma(dbapi_conn, _):
        dbapi_conn.cursor().execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)


def _run_seed(eng):
    """Patch the global engine/SessionLocal in the seed module and run."""
    SeedSession = sessionmaker(bind=eng)

    import scripts.seed_movies as seed_mod
    with (
        patch.object(seed_mod, "engine", eng),
        patch.object(seed_mod, "SessionLocal", SeedSession),
        patch("scripts.seed_movies.load_ml1m", side_effect=_make_fake_load_ml1m),
    ):
        seed_mod.seed_movies()


class TestSeedIdempotency:
    def test_first_run_inserts(self, seed_engine, capsys):
        _run_seed(seed_engine)
        with sessionmaker(bind=seed_engine)() as s:
            count = len(s.execute(select(Movie)).scalars().all())
        assert count == 3

    def test_second_run_does_not_duplicate(self, seed_engine):
        _run_seed(seed_engine)
        _run_seed(seed_engine)
        with sessionmaker(bind=seed_engine)() as s:
            count = len(s.execute(select(Movie)).scalars().all())
        assert count == 3
