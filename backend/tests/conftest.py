"""pytest fixtures shared across all test modules."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session

# Ensure app package is importable when running pytest from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.base import Base
from app.models import (  # noqa: F401 — registers all mappers
    Movie, User, Profile, ProfileFavourite, Rating, Interaction, Watchlist,
    UserSession, ContactMessage,
)

TEST_DATABASE_URL = "sqlite://"  # pure in-memory


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def set_pragma(dbapi_conn, _):
        dbapi_conn.cursor().execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)


@pytest.fixture
def db(engine) -> Session:
    """
    Wraps every test in a SAVEPOINT so IntegrityErrors can be caught and the
    test can still access the database afterward.  The outer connection-level
    transaction is never committed, so the schema is clean for the next test.
    """
    connection = engine.connect()
    # Begin an outer transaction that will be rolled back at teardown.
    outer_tx = connection.begin()

    # Create a SAVEPOINT that the Session will use; SQLAlchemy calls
    # ROLLBACK TO SAVEPOINT on Session.rollback() so it stays usable after
    # a failed flush.
    connection.begin_nested()

    TestSession = sessionmaker(bind=connection, autocommit=False, autoflush=False)
    session = TestSession()

    # Every time the session commits, re-establish the savepoint so the next
    # statement in the test still lives inside a rollback-able savepoint.
    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            connection.begin_nested()

    yield session

    session.close()
    outer_tx.rollback()
    connection.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_movie(session: Session, movie_id: int = 1, title: str = "Test Movie") -> Movie:
    m = Movie(id=movie_id, title=title, year=2000, genres=["Action"])
    session.add(m)
    session.flush()
    return m


def make_user(
    session: Session,
    username: str = "testuser",
    email: str = "test@example.com",
    password_hash: str = "fakehash",
) -> User:
    u = User(
        display_name="Test User",
        username=username,
        email=email,
        password_hash=password_hash,
    )
    session.add(u)
    session.flush()
    return u
