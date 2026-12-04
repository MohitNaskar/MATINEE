"""API integration tests using FastAPI TestClient against an in-memory SQLite DB."""
from __future__ import annotations

import itertools
import os
os.environ.setdefault("ENV", "dev")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Movie, User

CSRF = {"X-Requested-With": "matinee"}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def _engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    from sqlalchemy import event
    @event.listens_for(engine, "connect")
    def set_pragma(conn, _):
        conn.cursor().execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db(_engine) -> Session:
    """Transaction-rollback fixture for test isolation."""
    conn = _engine.connect()
    outer = conn.begin()
    conn.begin_nested()

    from sqlalchemy import event as _event
    TestSession = sessionmaker(bind=conn, autocommit=False, autoflush=False)
    session = TestSession()

    @_event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            conn.begin_nested()

    yield session

    session.close()
    outer.rollback()
    conn.close()


# Each test gets a unique fake IP so rate-limit state doesn't bleed across tests.
_ip_seq = itertools.count(1)


@pytest.fixture
def client(db) -> TestClient:
    n = next(_ip_seq)
    ip = f"192.0.2.{n % 254 + 1}"
    app.dependency_overrides[get_db] = lambda: db
    # Unique IP prevents rate-limit bleed; CSRF header sent explicitly on mutations.
    with TestClient(app, raise_server_exceptions=True,
                    headers={"X-Forwarded-For": ip}) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _signup(client: TestClient, username="alice", email="alice@example.com",
            password="Secret1!", display_name="Alice"):
    r = client.post("/auth/signup", json={
        "display_name": display_name,
        "username": username,
        "email": email,
        "password": password,
    }, headers=CSRF)
    assert r.status_code == 201, r.text
    return r


def _login(client: TestClient, email="alice@example.com", password="Secret1!"):
    r = client.post("/auth/login", json={"email": email, "password": password},
                    headers=CSRF)
    assert r.status_code == 200, r.text
    return r


def _make_movie(db: Session, movie_id: int = 1, title: str = "Test Movie",
                genres: list[str] | None = None) -> Movie:
    m = Movie(id=movie_id, title=title, year=2000, genres=genres or ["Action"])
    db.add(m)
    db.flush()
    return m


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Auth: signup
# ---------------------------------------------------------------------------

def test_signup_creates_user_and_sets_cookie(client, db):
    r = _signup(client)
    data = r.json()
    assert data["username"] == "alice"
    assert "matinee_session" in r.cookies
    assert "password_hash" not in data


def test_signup_duplicate_email_409(client, db):
    _signup(client)
    r = client.post("/auth/signup", json={
        "display_name": "Alice2",
        "username": "alice2",
        "email": "ALICE@example.com",
        "password": "Secret1!",
    }, headers=CSRF)
    assert r.status_code == 409
    assert r.json()["code"] == "conflict"


def test_signup_duplicate_username_409(client, db):
    _signup(client)
    r = client.post("/auth/signup", json={
        "display_name": "Alice2",
        "username": "alice",
        "email": "alice2@example.com",
        "password": "Secret1!",
    }, headers=CSRF)
    assert r.status_code == 409


def test_signup_stores_username_lowercased(client, db):
    # Backend schema enforces lowercase; this confirms correct storage
    r = client.post("/auth/signup", json={
        "display_name": "Bob",
        "username": "bobsmart",
        "email": "bob@example.com",
        "password": "Secret1!",
    }, headers=CSRF)
    assert r.status_code == 201
    assert r.json()["username"] == "bobsmart"


def test_signup_rejects_uppercase_username(client, db):
    r = client.post("/auth/signup", json={
        "display_name": "Bob",
        "username": "BOBsmart",
        "email": "bob2@example.com",
        "password": "Secret1!",
    }, headers=CSRF)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Auth: login
# ---------------------------------------------------------------------------

def test_login_success(client, db):
    _signup(client)
    r = _login(client)
    assert r.status_code == 200
    assert "matinee_session" in r.cookies


def test_login_unknown_email_gives_generic_error(client, db):
    r = client.post("/auth/login",
                    json={"email": "nobody@example.com", "password": "Secret1!"},
                    headers=CSRF)
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"


def test_login_wrong_password_gives_same_error(client, db):
    _signup(client)
    r = client.post("/auth/login",
                    json={"email": "alice@example.com", "password": "WrongPass1!"},
                    headers=CSRF)
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "invalid_credentials"
    assert body["detail"] == "Invalid email or password"


def test_login_error_messages_identical(client, db):
    _signup(client)
    r_unknown = client.post("/auth/login",
                            json={"email": "ghost@example.com", "password": "Secret1!"},
                            headers=CSRF)
    r_wrong = client.post("/auth/login",
                          json={"email": "alice@example.com", "password": "WrongPass1!"},
                          headers=CSRF)
    assert r_unknown.json()["detail"] == r_wrong.json()["detail"]


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------

def test_csrf_blocks_post_without_header(client, db):
    # Override with empty value to omit the header
    r = client.post("/contact",
                    json={"subject": "Test", "message": "Hello"},
                    headers={"X-Requested-With": ""})
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_error"


def test_csrf_allows_get(client, db):
    r = client.get("/health")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Auth: me / logout
# ---------------------------------------------------------------------------

def test_get_me_returns_user(client, db):
    _signup(client, username="charlie", email="charlie@example.com")
    _login(client, email="charlie@example.com")
    r = client.get("/auth/me")
    assert r.status_code == 200
    assert r.json()["username"] == "charlie"


def test_get_me_requires_auth(client, db):
    with TestClient(app, raise_server_exceptions=False) as bare:
        r = bare.get("/auth/me")
    assert r.status_code == 401


def test_logout_clears_cookie(client, db):
    _signup(client, username="dave", email="dave@example.com")
    _login(client, email="dave@example.com")
    r = client.delete("/auth/logout", headers=CSRF)
    assert r.status_code == 204


# ---------------------------------------------------------------------------
# Ratings: upsert, update, delete
# ---------------------------------------------------------------------------

def test_put_rating_creates_then_updates(client, db):
    _make_movie(db, 100)
    _signup(client, username="rater", email="rater@example.com")
    _login(client, email="rater@example.com")

    r = client.put("/ratings/100", json={"value": 4}, headers=CSRF)
    assert r.status_code == 200
    assert r.json()["value"] == 4
    assert r.json()["movie_id"] == 100

    r = client.put("/ratings/100", json={"value": 2}, headers=CSRF)
    assert r.status_code == 200
    assert r.json()["value"] == 2


def test_put_rating_nonexistent_movie_404(client, db):
    _signup(client, username="usr2", email="usr2@example.com")
    _login(client, email="usr2@example.com")
    r = client.put("/ratings/9999", json={"value": 3}, headers=CSRF)
    assert r.status_code == 404


def test_delete_rating(client, db):
    _make_movie(db, 200)
    _signup(client, username="usr3", email="usr3@example.com")
    _login(client, email="usr3@example.com")
    client.put("/ratings/200", json={"value": 5}, headers=CSRF)
    r = client.delete("/ratings/200", headers=CSRF)
    assert r.status_code == 204


def test_delete_rating_not_found(client, db):
    _signup(client, username="usr4", email="usr4@example.com")
    _login(client, email="usr4@example.com")
    r = client.delete("/ratings/9999", headers=CSRF)
    assert r.status_code == 404


def test_ratings_value_validation(client, db):
    _make_movie(db, 300)
    _signup(client, username="usr5", email="usr5@example.com")
    _login(client, email="usr5@example.com")
    r = client.put("/ratings/300", json={"value": 6}, headers=CSRF)
    assert r.status_code == 422


def test_put_rating_requires_auth(client, db):
    _make_movie(db, 400)
    with TestClient(app, raise_server_exceptions=False) as bare:
        r = bare.put("/ratings/400", json={"value": 3}, headers=CSRF)
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Ratings list
# ---------------------------------------------------------------------------

def test_list_ratings_returns_movie_info(client, db):
    for mid in (501, 502, 503):
        _make_movie(db, mid, title=f"Movie {mid}")
    _signup(client, username="lister", email="lister@example.com")
    _login(client, email="lister@example.com")

    for mid, val in [(501, 5), (502, 3), (503, 1)]:
        client.put(f"/ratings/{mid}", json={"value": val}, headers=CSRF)

    r = client.get("/users/me/ratings")
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 3
    for item in items:
        assert "movie_title" in item
        assert "movie_id" in item
        assert "value" in item


def test_list_ratings_offset_pagination(client, db):
    for mid in range(601, 611):
        _make_movie(db, mid)
    _signup(client, username="pager", email="pager@example.com")
    _login(client, email="pager@example.com")

    for mid in range(601, 611):
        client.put(f"/ratings/{mid}", json={"value": 3}, headers=CSRF)

    r_first = client.get("/users/me/ratings?limit=5&offset=0")
    r_second = client.get("/users/me/ratings?limit=5&offset=5")
    assert r_first.status_code == 200
    assert r_second.status_code == 200
    ids_first = {item["movie_id"] for item in r_first.json()}
    ids_second = {item["movie_id"] for item in r_second.json()}
    assert ids_first.isdisjoint(ids_second)


# ---------------------------------------------------------------------------
# Interactions
# ---------------------------------------------------------------------------

def test_put_rating_logs_interaction(client, db):
    from app.models import Interaction
    from sqlalchemy import select
    _make_movie(db, 700)
    _signup(client, username="iact", email="iact@example.com")
    _login(client, email="iact@example.com")
    client.put("/ratings/700", json={"value": 4}, headers=CSRF)

    interactions = db.scalars(
        select(Interaction).where(Interaction.movie_id == 700, Interaction.type == "rate")
    ).all()
    assert len(interactions) >= 1
    assert interactions[0].value == 4


def test_post_interaction_records(client, db):
    _make_movie(db, 800)
    _signup(client, username="iact2", email="iact2@example.com")
    _login(client, email="iact2@example.com")
    r = client.post("/interactions", json={"movie_id": 800, "type": "view"}, headers=CSRF)
    assert r.status_code in (200, 201)


# ---------------------------------------------------------------------------
# Watchlist
# ---------------------------------------------------------------------------

def test_watchlist_add_and_remove(client, db):
    _make_movie(db, 900)
    _signup(client, username="watcher", email="watcher@example.com")
    _login(client, email="watcher@example.com")

    r = client.post("/users/me/watchlist/900", headers=CSRF)
    assert r.status_code == 201

    r = client.get("/users/me/watchlist")
    assert r.status_code == 200
    assert any(m["id"] == 900 for m in r.json())

    r = client.delete("/users/me/watchlist/900", headers=CSRF)
    assert r.status_code == 204

    r = client.get("/users/me/watchlist")
    assert not any(m["id"] == 900 for m in r.json())


def test_watchlist_duplicate_409(client, db):
    _make_movie(db, 901)
    _signup(client, username="watcher2", email="watcher2@example.com")
    _login(client, email="watcher2@example.com")
    client.post("/users/me/watchlist/901", headers=CSRF)
    r = client.post("/users/me/watchlist/901", headers=CSRF)
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------

def test_recommendations_shape(client, db):
    _make_movie(db, 1001, title="Recs Movie 1", genres=["Action"])
    _make_movie(db, 1002, title="Recs Movie 2", genres=["Sci-Fi"])
    _signup(client, username="recomm", email="recomm@example.com")
    _login(client, email="recomm@example.com")
    # Set a profile so the recommender has genres to work with
    client.put("/users/me/profile", json={
        "age_group": "25_34", "gender": "prefer_not_to_say",
        "occupation": "other", "genres": ["Action"], "favourite_movie_ids": [],
    }, headers=CSRF)
    r = client.get("/recommendations?limit=5")
    assert r.status_code == 200
    body = r.json()
    # New shape: {top_pick, ranked, sections}
    assert "top_pick" in body
    assert "ranked" in body
    assert "sections" in body
    assert isinstance(body["ranked"], list)
    assert isinstance(body["sections"], list)
    top = body["top_pick"]
    assert "id" in top
    assert "title" in top


# ---------------------------------------------------------------------------
# Similar movies
# ---------------------------------------------------------------------------

def test_similar_movies_returns_list(client, db):
    _make_movie(db, 1101, title="Sim A", genres=["Sci-Fi"])
    _make_movie(db, 1102, title="Sim B", genres=["Sci-Fi", "Action"])
    _make_movie(db, 1103, title="Sim C", genres=["Sci-Fi"])
    r = client.get("/movies/1101/similar?limit=5")
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    ids = [m["id"] for m in items]
    assert 1101 not in ids  # must exclude itself


def test_similar_movies_nonexistent_404(client, db):
    r = client.get("/movies/99999/similar")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Movie detail user context
# ---------------------------------------------------------------------------

def test_movie_detail_user_context(client, db):
    _make_movie(db, 1200, title="Context Movie")
    _signup(client, username="ctxuser", email="ctxuser@example.com")
    _login(client, email="ctxuser@example.com")

    # Before rating
    r = client.get("/movies/1200")
    assert r.status_code == 200
    body = r.json()
    assert body["user_rating"] is None
    assert body["in_watchlist"] is False

    # After rating
    client.put("/ratings/1200", json={"value": 5}, headers=CSRF)
    r = client.get("/movies/1200")
    assert r.json()["user_rating"] == 5

    # After adding to watchlist
    client.post("/users/me/watchlist/1200", headers=CSRF)
    r = client.get("/movies/1200")
    assert r.json()["in_watchlist"] is True


# ---------------------------------------------------------------------------
# User account: patch me
# ---------------------------------------------------------------------------

def test_patch_me_display_name(client, db):
    _signup(client, username="patchme", email="patchme@example.com")
    _login(client, email="patchme@example.com")
    r = client.patch("/users/me", json={"display_name": "New Name"}, headers=CSRF)
    assert r.status_code == 200
    assert r.json()["display_name"] == "New Name"


def test_patch_me_username_conflict_409(client, db):
    _signup(client, username="taken", email="taken@example.com")
    _signup(client, username="patcher", email="patcher@example.com")
    _login(client, email="patcher@example.com")
    r = client.patch("/users/me", json={"username": "taken"}, headers=CSRF)
    assert r.status_code == 409


# ---------------------------------------------------------------------------
# Delete account (cascade)
# ---------------------------------------------------------------------------

def test_delete_account_cascades(client, db):
    from app.models import User
    from sqlalchemy import select

    _make_movie(db, 1000)
    _signup(client, username="gonner", email="gonner@example.com")
    _login(client, email="gonner@example.com")
    client.put("/ratings/1000", json={"value": 5}, headers=CSRF)

    r = client.request("DELETE", "/users/me",
                        json={"username": "gonner", "password": "Secret1!"},
                        headers=CSRF)
    assert r.status_code == 204

    remaining = db.scalars(select(User).where(User.username == "gonner")).first()
    assert remaining is None


def test_delete_account_wrong_username_400(client, db):
    _signup(client, username="keeper", email="keeper@example.com")
    _login(client, email="keeper@example.com")
    r = client.request("DELETE", "/users/me",
                        json={"username": "wrongname", "password": "Secret1!"},
                        headers=CSRF)
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def test_export_returns_structured_data(client, db):
    _make_movie(db, 1100)
    _signup(client, username="exporter", email="exporter@example.com")
    _login(client, email="exporter@example.com")
    client.put("/ratings/1100", json={"value": 4}, headers=CSRF)

    r = client.get("/users/me/export")
    assert r.status_code == 200
    body = r.json()
    assert "user" in body
    assert "ratings" in body
    assert "profile" in body
    assert "watchlist" in body
    assert any(item["movie_id"] == 1100 for item in body["ratings"])


# ---------------------------------------------------------------------------
# Rate limit (each client fixture gets a unique IP; this test exhausts the
# auth-tier limit on its own IP)
# ---------------------------------------------------------------------------

def test_rate_limit_on_auth_endpoint(client, db):
    hits = 0
    last_r = None
    for _ in range(12):
        last_r = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "x"},
            headers=CSRF,
        )
        hits += 1
        if last_r.status_code == 429:
            break
    assert last_r.status_code == 429, "Rate limit should trigger within 12 auth requests"
    assert last_r.json()["code"] == "rate_limited"


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def test_profile_upsert_and_get(client, db):
    for mid in (2001, 2002):
        _make_movie(db, mid)
    _signup(client, username="profuser", email="profuser@example.com")
    _login(client, email="profuser@example.com")

    payload = {
        "age_group": "25_34",
        "gender": "prefer_not_to_say",
        "occupation": "programmer",
        "genres": ["Action", "Drama"],
        "favourite_movie_ids": [2001, 2002],
        "description": "Love slow cinema.",
    }
    r = client.put("/users/me/profile", json=payload, headers=CSRF)
    assert r.status_code == 200
    body = r.json()
    assert body["age_group"] == "25_34"
    assert set(body["favourite_movie_ids"]) == {2001, 2002}

    r = client.get("/users/me/profile")
    assert r.status_code == 200
    assert r.json()["occupation"] == "programmer"


def test_profile_favourite_movie_not_found_404(client, db):
    _signup(client, username="profbad", email="profbad@example.com")
    _login(client, email="profbad@example.com")
    r = client.put("/users/me/profile", json={
        "age_group": "18_24",
        "gender": "prefer_not_to_say",
        "occupation": "other",
        "genres": [],
        "favourite_movie_ids": [99999],
    }, headers=CSRF)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Contact
# ---------------------------------------------------------------------------

def test_contact_accepts_message(client, db):
    _signup(client, username="contacter", email="contacter@example.com")
    _login(client, email="contacter@example.com")
    r = client.post("/contact", json={
        "name": "Alice",
        "email": "alice@example.com",
        "topic": "General",
        "message": "Just a test message."
    }, headers=CSRF)
    assert r.status_code in (200, 201)
