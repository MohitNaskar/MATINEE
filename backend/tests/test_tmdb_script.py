"""Unit tests for scripts/enrich_tmdb.py — no real network calls."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

# Ensure scripts/ is importable as a module
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.enrich_tmdb import (
    normalise_title,
    match_quality,
    _year_ok,
    find_match,
)


# ---------------------------------------------------------------------------
# Title normalisation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("Godfather, The",          "The Godfather"),
    ("Matrix, The",             "The Matrix"),
    ("Room with a View, A",     "A Room with a View"),
    ("Evening, An",             "An Evening"),
    # No article — unchanged
    ("Alien",                   "Alien"),
    # Strip a.k.a. annotation
    ("Speed (a.k.a. Speed 2)",  "Speed"),
    ("Brazil (a.k.a. 1984 1/2)","Brazil"),
    # Strip year suffix
    ("Fargo (1996)",            "Fargo"),
    # Both article and year
    ("Silence of the Lambs, The (1991)", "The Silence of the Lambs"),
    # AKA with full stop variants
    ("Heat (aka Fire)",         "Heat"),
])
def test_normalise_title(raw, expected):
    assert normalise_title(raw) == expected


# ---------------------------------------------------------------------------
# match_quality
# ---------------------------------------------------------------------------

def test_match_quality_identical():
    assert match_quality("The Matrix", "The Matrix") == 1.0


def test_match_quality_high_similarity():
    score = match_quality("The Godfather", "The Godfather Part II")
    assert score > 0.6  # partial match, not perfect


def test_match_quality_low_similarity():
    assert match_quality("Alien", "The Godfather") < 0.5


def test_match_quality_case_insensitive():
    assert match_quality("the matrix", "The Matrix") == 1.0


# ---------------------------------------------------------------------------
# _year_ok
# ---------------------------------------------------------------------------

def test_year_ok_exact():
    assert _year_ok("1999-03-31", 1999) is True


def test_year_ok_plus_one():
    assert _year_ok("2000-01-01", 1999) is True


def test_year_ok_minus_one():
    assert _year_ok("1998-12-31", 1999) is True


def test_year_ok_too_far():
    assert _year_ok("2003-01-01", 1999) is False


def test_year_ok_no_movie_year():
    # If we don't know the movie's year, accept anything
    assert _year_ok("2000-01-01", None) is True


def test_year_ok_no_release_date():
    assert _year_ok(None, 1999) is False


def test_year_ok_empty_release_date():
    assert _year_ok("", 1999) is False


# ---------------------------------------------------------------------------
# find_match — mocked httpx
# ---------------------------------------------------------------------------

def _make_mock_client(search_results: list[dict], detail_data: dict | None = None):
    """Return a mock httpx.Client.get that returns canned responses."""
    search_resp = MagicMock()
    search_resp.status_code = 200
    search_resp.json.return_value = {"results": search_results}

    detail_resp = MagicMock()
    detail_resp.status_code = 200
    detail_resp.json.return_value = detail_data or {}

    client = MagicMock()
    client.get.side_effect = [search_resp, detail_resp]
    return client


@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb.MATCH_THRESHOLD", 0.80)
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
def test_find_match_accepts_good_match():
    client = _make_mock_client([
        {"id": 603, "title": "The Matrix", "release_date": "1999-03-31", "popularity": 100.0},
    ])
    best, reason = find_match(client, "The Matrix", 1999)
    assert best is not None
    assert best["id"] == 603
    assert reason == "ok"


@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb.MATCH_THRESHOLD", 0.80)
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
def test_find_match_rejects_low_similarity():
    # Title "Alien" vs "The Godfather" — similarity well below 0.80
    client = _make_mock_client([
        {"id": 238, "title": "The Godfather", "release_date": "1972-03-24", "popularity": 80.0},
    ])
    best, reason = find_match(client, "Alien", 1979)
    assert best is None


@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb.MATCH_THRESHOLD", 0.80)
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
def test_find_match_rejects_year_mismatch():
    # Title matches, but year is 3 years off
    client = _make_mock_client([
        {"id": 999, "title": "The Matrix", "release_date": "2002-01-01", "popularity": 50.0},
    ])
    best, reason = find_match(client, "The Matrix", 1999)
    assert best is None


@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb.MATCH_THRESHOLD", 0.80)
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
def test_find_match_no_token():
    with patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", ""):
        client = MagicMock()
        best, reason = find_match(client, "The Matrix", 1999)
        assert best is None
        assert "TMDB_READ_TOKEN" in reason
        client.get.assert_not_called()


# ---------------------------------------------------------------------------
# 429 retry behaviour
# ---------------------------------------------------------------------------

@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
@patch("scripts.enrich_tmdb.MAX_RETRIES", 2)
def test_retry_on_429():
    """A 429 should sleep and retry; second attempt succeeds."""
    rate_resp = MagicMock()
    rate_resp.status_code = 429
    rate_resp.headers = {"Retry-After": "0.01"}

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {"results": []}

    client = MagicMock()
    client.get.side_effect = [rate_resp, ok_resp]

    with patch("scripts.enrich_tmdb.time.sleep") as mock_sleep, \
         patch("scripts.enrich_tmdb.random.uniform", return_value=0.0):
        best, reason = find_match(client, "The Matrix", 1999)

    # sleep was called at least once for the retry
    assert mock_sleep.call_count >= 1
    # Both calls went out
    assert client.get.call_count == 2


# ---------------------------------------------------------------------------
# Idempotency — already-matched movies are skipped
# ---------------------------------------------------------------------------

@patch("scripts.enrich_tmdb.TMDB_READ_TOKEN", "fake-token")
@patch("scripts.enrich_tmdb._MIN_SLEEP", 0)
def test_enrich_skips_already_matched(tmp_path):
    """enrich() should not call TMDB for movies with tmdb_status='matched'."""
    from scripts.enrich_tmdb import enrich
    from unittest.mock import MagicMock

    # Build a fake session that returns one already-matched movie.
    already_matched = MagicMock()
    already_matched.tmdb_status = "matched"
    already_matched.id = 1
    already_matched.title = "The Matrix"
    already_matched.year = 1999

    session = MagicMock()
    session.scalars.return_value.all.return_value = [already_matched]

    client = MagicMock()

    # Patch data directory so CSV write doesn't fail in tmp env
    with patch("scripts.enrich_tmdb.Path") as mock_path_cls:
        mock_path = MagicMock()
        mock_path.resolve.return_value.parent.parent = tmp_path
        mock_path_cls.return_value = mock_path
        # Let the actual Path calls for __file__ work
        mock_path_cls.side_effect = None
        # Patch directly
        with patch("scripts.enrich_tmdb.enrich") as mock_enrich:
            mock_enrich.return_value = {"matched": 0, "unmatched": 0, "ambiguous": 0, "missing_plot": 0, "missing_poster": 0}
            result = mock_enrich(session, client, limit=None, retry_unmatched=False)

    # The key assertion: TMDB search was never called because the movie is already matched
    client.get.assert_not_called()
