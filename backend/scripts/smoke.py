#!/usr/bin/env python
"""Smoke test: exercises the happy path against a running server.

Usage (server must be running on BASE_URL):
    python scripts/smoke.py
    BASE_URL=http://localhost:8001 python scripts/smoke.py
"""
import sys
import time
import uuid
import random
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import requests
except ImportError:
    sys.exit("Install requests: pip install requests")

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
CSRF = {"X-Requested-With": "matinee"}

# Unique credentials per run so repeated runs don't collide
_tag = uuid.uuid4().hex[:8]
EMAIL = f"smoke_{_tag}@example.com"
USERNAME = f"smoke_{_tag}"
PASSWORD = "Smoke1Pass!"


def step(label: str):
    print(f"  {label} ...", end=" ", flush=True)


def ok(detail: str = ""):
    print(f"OK{' — ' + detail if detail else ''}")


def fail(label: str, r):
    print(f"FAIL")
    print(f"    {r.status_code} {r.text[:300]}")
    sys.exit(f"Smoke test failed at: {label}")


def run():
    s = requests.Session()
    s.headers.update(CSRF)

    print(f"\nSmoke test against {BASE_URL}\n")

    # 1. Health check
    step("GET /health")
    r = s.get(f"{BASE_URL}/health")
    if r.status_code != 200 or r.json().get("status") != "ok":
        fail("health", r)
    ok()

    # 2. Signup
    step("POST /auth/signup")
    r = s.post(f"{BASE_URL}/auth/signup", json={
        "display_name": "Smoke User",
        "username": USERNAME,
        "email": EMAIL,
        "password": PASSWORD,
    })
    if r.status_code != 201:
        fail("signup", r)
    user = r.json()
    ok(f"user_id={user['id'][:8]}…")

    # 3. Auth: me
    step("GET /auth/me")
    r = s.get(f"{BASE_URL}/auth/me")
    if r.status_code != 200 or r.json()["username"] != USERNAME:
        fail("auth/me", r)
    ok()

    # 4. Profile setup (pick movies that exist in the DB)
    step("PUT /users/me/profile")
    r = s.put(f"{BASE_URL}/users/me/profile", json={
        "age_group": "25_34",
        "gender": "prefer_not_to_say",
        "occupation": "programmer",
        "genres": ["Sci-Fi", "Drama"],
        "favourite_movie_ids": [],
        "description": "Smoke test user.",
    })
    if r.status_code != 200:
        fail("profile", r)
    ok()

    # 5. Recommendations
    step("GET /recommendations")
    r = s.get(f"{BASE_URL}/recommendations?limit=5")
    if r.status_code != 200:
        fail("recommendations", r)
    recs = r.json()
    # Shape: {top_pick, ranked, sections}
    if "top_pick" not in recs or "ranked" not in recs or "sections" not in recs:
        fail("recommendations shape", r)
    ranked = recs["ranked"]
    ok(f"top_pick={recs['top_pick']['id']}, {len(ranked)} ranked")

    # 6. Rate a movie (use top_pick, or first ranked, or fallback to id=1)
    movie_id = recs["top_pick"]["id"] if recs["top_pick"]["id"] != 0 else (ranked[0]["id"] if ranked else 1)
    step(f"PUT /ratings/{movie_id}")
    r = s.put(f"{BASE_URL}/ratings/{movie_id}", json={"value": 4})
    if r.status_code != 200:
        fail(f"put_rating/{movie_id}", r)
    ok(f"value={r.json()['value']}")

    # 7. Ratings list
    step("GET /users/me/ratings")
    r = s.get(f"{BASE_URL}/users/me/ratings")
    if r.status_code != 200:
        fail("list_ratings", r)
    ok(f"{len(r.json())} rated")

    # 8. Interaction
    step("POST /interactions")
    r = s.post(f"{BASE_URL}/interactions", json={"movie_id": movie_id, "type": "view"})
    if r.status_code not in (200, 201):
        fail("interactions", r)
    ok()

    # 9. Watchlist
    step(f"POST /users/me/watchlist/{movie_id}")
    r = s.post(f"{BASE_URL}/users/me/watchlist/{movie_id}")
    if r.status_code not in (201, 409):  # 409 if already added
        fail("watchlist add", r)
    ok()

    # 10. Export
    step("GET /users/me/export")
    r = s.get(f"{BASE_URL}/users/me/export")
    if r.status_code != 200:
        fail("export", r)
    export = r.json()
    if "user" not in export or "ratings" not in export:
        fail("export shape", r)
    ok()

    # 11. Re-fetch recommendations (should update after rating)
    step("GET /recommendations (post-rating)")
    r = s.get(f"{BASE_URL}/recommendations?limit=5")
    if r.status_code != 200:
        fail("recommendations post-rating", r)
    ok(f"{len(r.json())} items")

    # 12. Logout
    step("DELETE /auth/logout")
    r = s.delete(f"{BASE_URL}/auth/logout")
    if r.status_code != 204:
        fail("logout", r)
    ok()

    # 13. Confirm session is gone
    step("GET /auth/me (post-logout)")
    r = s.get(f"{BASE_URL}/auth/me")
    if r.status_code != 401:
        fail("post-logout auth", r)
    ok("got 401 as expected")

    print(f"\n  All checks passed.\n")


if __name__ == "__main__":
    run()
