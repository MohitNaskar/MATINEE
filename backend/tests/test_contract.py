"""Contract test: verify all frontend-called endpoints exist in the OpenAPI schema.

Fetches /openapi.json from a running server (or imports app directly) and
checks that every path/method the frontend client calls is present.

Usage:
    python -m pytest tests/test_contract.py          # imports app directly (no server needed)
    BASE_URL=http://localhost:8000 pytest tests/test_contract.py::test_contract_live
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ---------------------------------------------------------------------------
# Frontend API surface — keep in sync with src/api/client.ts
# ---------------------------------------------------------------------------
EXPECTED_ROUTES: list[tuple[str, str]] = [
    ("POST",   "/auth/signup"),
    ("POST",   "/auth/login"),
    ("DELETE", "/auth/logout"),
    ("GET",    "/auth/me"),
    ("GET",    "/users/me"),
    ("PATCH",  "/users/me"),
    ("DELETE", "/users/me"),
    ("GET",    "/users/me/profile"),
    ("PUT",    "/users/me/profile"),
    ("GET",    "/users/me/ratings"),
    ("PUT",    "/ratings/{movie_id}"),
    ("DELETE", "/ratings/{movie_id}"),
    ("GET",    "/movies/{movie_id}"),
    ("GET",    "/movies/search"),
    ("POST",   "/interactions"),
    ("GET",    "/recommendations"),
    ("GET",    "/users/me/watchlist"),
    ("POST",   "/users/me/watchlist/{movie_id}"),
    ("DELETE", "/users/me/watchlist/{movie_id}"),
    ("GET",    "/users/me/export"),
    ("POST",   "/contact"),
    ("GET",    "/movies/{movie_id}/similar"),
]


def _load_schema_from_app() -> dict:
    from app.main import app
    return app.openapi()


def _check_schema(schema: dict) -> list[str]:
    paths = schema.get("paths", {})
    missing = []
    for method, path in EXPECTED_ROUTES:
        path_item = paths.get(path, {})
        if method.lower() not in path_item:
            missing.append(f"{method} {path}")
    return missing


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_contract_via_import():
    """Check the schema without a running server."""
    schema = _load_schema_from_app()
    missing = _check_schema(schema)
    assert not missing, (
        f"The following frontend-required routes are missing from the API:\n"
        + "\n".join(f"  {m}" for m in missing)
    )


def test_contract_live():
    """Check the schema against a running server (skipped if BASE_URL not set)."""
    base = os.environ.get("BASE_URL", "").rstrip("/")
    if not base:
        pytest.skip("Set BASE_URL to run the live contract test")

    try:
        import requests
    except ImportError:
        pytest.skip("requests not installed")

    r = requests.get(f"{base}/openapi.json", timeout=5)
    assert r.status_code == 200, f"Could not fetch /openapi.json: {r.status_code}"
    missing = _check_schema(r.json())
    assert not missing, (
        f"Routes missing from live server {base}:\n"
        + "\n".join(f"  {m}" for m in missing)
    )
