"""TMDB enrichment script — offline batch, never called during user requests.

Usage (from backend/ directory):
    python -m scripts.enrich_tmdb
    python -m scripts.enrich_tmdb --limit 50
    python -m scripts.enrich_tmdb --retry-unmatched
    python -m scripts.enrich_tmdb --limit 100 --retry-unmatched

Environment variables (beyond DATABASE_URL / ENV from app/config.py):
    TMDB_READ_TOKEN   — required; Bearer token from TMDB
    TMDB_IMAGE_BASE   — default https://image.tmdb.org/t/p/
    POSTER_SIZE       — default w342
    MATCH_THRESHOLD   — similarity threshold, default 0.80
    TMDB_RPS          — requests per second, default 10
"""
from __future__ import annotations

import argparse
import csv
import difflib
import logging
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Add parent dir to path so we can import app.*
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from sqlalchemy import create_engine, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app import config as _cfg
from app.models.movie import Movie

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("enrich_tmdb")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

TMDB_BASE = "https://api.themoviedb.org/3"
TMDB_READ_TOKEN: str = os.environ.get("TMDB_READ_TOKEN", "")
TMDB_IMAGE_BASE: str = os.environ.get(
    "TMDB_IMAGE_BASE", getattr(_cfg, "TMDB_IMAGE_BASE", "https://image.tmdb.org/t/p/")
)
POSTER_SIZE: str = os.environ.get(
    "POSTER_SIZE", getattr(_cfg, "POSTER_SIZE", "w342")
)
MATCH_THRESHOLD: float = float(os.environ.get("MATCH_THRESHOLD", "0.80"))
TMDB_RPS: float = float(os.environ.get("TMDB_RPS", "10"))
_MIN_SLEEP = 1.0 / TMDB_RPS  # seconds between requests

COMMIT_EVERY = 50
MAX_RETRIES = 3

# ---------------------------------------------------------------------------
# Title normalisation
# ---------------------------------------------------------------------------

# Trailing articles to move to the front (English + common foreign).
_TRAILING_ARTICLES = re.compile(
    r"^(.*),\s+(The|A|An|Les|Le|La|L'|Los|Las|Der|Die|Das|Den|Det|De|Het|Een|Il|Lo|Gli|I|Un|Una|Une|El|Un|Os|As)\s*$",
    re.IGNORECASE,
)
# Strip (a.k.a. ...) or (aka ...) alternate title notes.
_AKA_PATTERN = re.compile(r"\s*\(a\.?k\.?a\.?[^)]*\)", re.IGNORECASE)
# Strip trailing year annotation like " (1999)" that MovieLens sometimes appends.
_YEAR_SUFFIX = re.compile(r"\s*\(\d{4}\)\s*$")


def normalise_title(title: str) -> str:
    """Return a clean title suitable for TMDB search."""
    t = title.strip()
    t = _AKA_PATTERN.sub("", t)
    t = _YEAR_SUFFIX.sub("", t)
    t = t.strip()
    m = _TRAILING_ARTICLES.match(t)
    if m:
        t = f"{m.group(2)} {m.group(1)}".strip()
    return t


def match_quality(query: str, candidate: str) -> float:
    """Return normalised similarity [0, 1] between query and candidate titles."""
    return difflib.SequenceMatcher(
        None, query.lower(), candidate.lower()
    ).ratio()


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TMDB_READ_TOKEN}"}


def _get(client: httpx.Client, url: str, **params) -> dict:
    """GET with retry on 429/5xx; honours Retry-After; returns parsed JSON."""
    for attempt in range(MAX_RETRIES + 1):
        time.sleep(_MIN_SLEEP)
        try:
            r = client.get(url, params=params, headers=_headers(), timeout=10)
        except httpx.RequestError as exc:
            logger.warning("Request error on %s: %s", url, exc)
            if attempt < MAX_RETRIES:
                time.sleep(2 ** attempt + random.uniform(0, 0.5))
                continue
            raise

        if r.status_code == 200:
            return r.json()

        if r.status_code == 429 or r.status_code >= 500:
            retry_after = float(r.headers.get("Retry-After", 2 ** attempt))
            jitter = random.uniform(0, 0.5)
            wait = retry_after + jitter
            logger.warning(
                "HTTP %d on %s — retrying in %.1fs (attempt %d/%d)",
                r.status_code, url, wait, attempt + 1, MAX_RETRIES,
            )
            if attempt < MAX_RETRIES:
                time.sleep(wait)
                continue
            r.raise_for_status()

        r.raise_for_status()

    return {}  # unreachable


# ---------------------------------------------------------------------------
# Matching logic
# ---------------------------------------------------------------------------

def _year_ok(candidate_release: Optional[str], movie_year: Optional[int]) -> bool:
    if movie_year is None:
        return True
    if not candidate_release:
        return False
    try:
        c_year = int(candidate_release[:4])
        return abs(c_year - movie_year) <= 1
    except (ValueError, IndexError):
        return False


def find_match(
    client: httpx.Client,
    normalised_title: str,
    movie_year: Optional[int],
) -> tuple[Optional[dict], str]:
    """
    Search TMDB for a movie. Return (best_result, reason_string).
    best_result is the raw TMDB result dict or None.
    """
    if not TMDB_READ_TOKEN:
        return None, "TMDB_READ_TOKEN not set"

    params: dict = {"query": normalised_title, "language": "en-US"}
    if movie_year:
        params["year"] = movie_year

    try:
        data = _get(client, f"{TMDB_BASE}/search/movie", **params)
    except Exception as exc:
        return None, f"search error: {exc}"

    results = data.get("results", [])
    candidates = [
        r for r in results
        if _year_ok(r.get("release_date"), movie_year)
        and match_quality(normalised_title, r.get("title", "")) >= MATCH_THRESHOLD
    ]

    if not candidates:
        return None, "no candidates above threshold"

    # Pick highest popularity among qualified candidates.
    best = max(candidates, key=lambda r: r.get("popularity", 0))
    return best, "ok"


def fetch_details(client: httpx.Client, tmdb_id: int) -> dict:
    """Fetch full movie details from TMDB."""
    try:
        return _get(client, f"{TMDB_BASE}/movie/{tmdb_id}")
    except Exception as exc:
        logger.warning("Could not fetch details for tmdb_id=%d: %s", tmdb_id, exc)
        return {}


# ---------------------------------------------------------------------------
# Main enrichment loop
# ---------------------------------------------------------------------------

def enrich(
    session: Session,
    client: httpx.Client,
    limit: Optional[int],
    retry_unmatched: bool,
) -> dict[str, int]:
    """Run one enrichment pass. Returns count dict."""
    stmt = select(Movie).where(Movie.tmdb_status.is_(None))
    if retry_unmatched:
        stmt = select(Movie).where(
            or_(Movie.tmdb_status.is_(None), Movie.tmdb_status == "unmatched")
        )

    movies: list[Movie] = session.scalars(stmt).all()
    if limit:
        movies = movies[:limit]

    counts = {"matched": 0, "unmatched": 0, "ambiguous": 0, "missing_plot": 0, "missing_poster": 0}
    report_rows: list[dict] = []

    for idx, movie in enumerate(movies):
        if movie.tmdb_status == "matched":
            continue

        norm = normalise_title(movie.title)
        logger.info("[%d/%d] %r → %r", idx + 1, len(movies), movie.title, norm)

        try:
            best, reason = find_match(client, norm, movie.year)
        except Exception as exc:
            logger.error("Unexpected error for movie %d: %s", movie.id, exc)
            report_rows.append({
                "movie_id": movie.id, "title": movie.title,
                "year": movie.year, "tmdb_status": "error", "reason": str(exc),
            })
            continue

        now = datetime.now(timezone.utc)

        if best is None:
            movie.tmdb_status = "unmatched"
            movie.tmdb_checked_at = now
            counts["unmatched"] += 1
            logger.info("  → unmatched: %s", reason)
            report_rows.append({
                "movie_id": movie.id, "title": movie.title,
                "year": movie.year, "tmdb_status": "unmatched", "reason": reason,
            })
        else:
            tmdb_id = best["id"]
            details = fetch_details(client, tmdb_id)

            movie.tmdb_id = tmdb_id
            movie.tmdb_status = "matched"
            movie.tmdb_checked_at = now
            movie.imdb_id = details.get("imdb_id") or movie.imdb_id
            movie.plot = details.get("overview") or None
            movie.poster_path = details.get("poster_path") or None

            counts["matched"] += 1
            if not movie.plot:
                counts["missing_plot"] += 1
            if not movie.poster_path:
                counts["missing_poster"] += 1

            logger.info("  → matched tmdb_id=%d %r", tmdb_id, best.get("title"))
            report_rows.append({
                "movie_id": movie.id, "title": movie.title,
                "year": movie.year, "tmdb_status": "matched",
                "reason": f"tmdb_id={tmdb_id}",
            })

        if (idx + 1) % COMMIT_EVERY == 0:
            session.commit()
            logger.info("  committed %d films so far", idx + 1)

    session.commit()

    # Write CSV report.
    report_path = Path(__file__).resolve().parent.parent / "data" / "tmdb_report.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["movie_id", "title", "year", "tmdb_status", "reason"])
        writer.writeheader()
        writer.writerows(report_rows)
    logger.info("Report written to %s", report_path)

    return counts


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich movies table from TMDB.")
    parser.add_argument("--limit", type=int, default=None,
                        help="Process at most N films (default: all)")
    parser.add_argument("--retry-unmatched", action="store_true",
                        help="Also re-process previously unmatched films")
    args = parser.parse_args()

    if not TMDB_READ_TOKEN:
        sys.exit("TMDB_READ_TOKEN environment variable is not set.")

    engine = create_engine(
        _cfg.DATABASE_URL,
        connect_args={"check_same_thread": False} if "sqlite" in _cfg.DATABASE_URL else {},
    )
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with SessionLocal() as session, httpx.Client() as client:
        counts = enrich(session, client, limit=args.limit, retry_unmatched=args.retry_unmatched)

    print("\n── TMDB enrichment summary ──────────────────")
    print(f"  matched        : {counts['matched']}")
    print(f"  unmatched      : {counts['unmatched']}")
    print(f"  ambiguous      : {counts['ambiguous']}")
    print(f"  missing plot   : {counts['missing_plot']}")
    print(f"  missing poster : {counts['missing_poster']}")
    print("─────────────────────────────────────────────\n")


if __name__ == "__main__":
    main()
