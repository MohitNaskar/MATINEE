"""Template-based reason generation from Evidence structs.

Reasons are deterministic, grounded only in model evidence, and never
require an LLM. They are the guaranteed fallback for every recommendation.
"""
from __future__ import annotations

from .evidence import Evidence


def generate_reason(ev: Evidence) -> str:
    """Return a one-sentence plain-text reason for a recommendation.

    Rules (in priority order):
    1. If anchor found and shared genres exist → "Because you liked <anchor>: shares <genres>."
    2. If anchor found, no shared genres → "Similar in style to <anchor>."
    3. No anchor, content signal → "Shares <genres> with movies you've enjoyed." (if genres)
    4. No anchor, ALS signal → "Fans of your watched movies also enjoyed this."
    5. Popularity fallback → "Popular in <genres>." (if genres) or "Popular right now."
    """
    signal = ev.dominant_signal

    # 1 & 2 — anchor-based
    if ev.anchor_movie:
        anchor = _strip_year(ev.anchor_movie)
        if ev.shared_genres:
            genres_str = _join_genres(ev.shared_genres)
            return f"You might like this — shares {genres_str} with {anchor}."
        else:
            return f"You might like this — similar in style to {anchor}."

    # 3 — content signal, no anchor
    if signal in ("content", "both") and ev.shared_genres:
        genres_str = _join_genres(ev.shared_genres)
        return f"Shares {genres_str} with movies you've enjoyed."

    # 4 — ALS / collaborative signal
    if signal in ("als", "both"):
        return "Fans of your watched movies also enjoyed this."

    # 5 — popularity fallback (no personal signal at all)
    if ev.shared_genres:
        genres_str = _join_genres(ev.shared_genres)
        return f"Popular in {genres_str}."
    return "Popular right now."


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_year(title: str) -> str:
    """Remove trailing (YYYY) from a movie title."""
    import re
    return re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()


def _join_genres(genres: list[str]) -> str:
    """Format up to three genres as a readable string."""
    top = genres[:3]
    if len(top) == 1:
        return top[0]
    if len(top) == 2:
        return f"{top[0]} and {top[1]}"
    return f"{top[0]}, {top[1]}, and {top[2]}"
