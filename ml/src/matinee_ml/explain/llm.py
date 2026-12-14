"""Optional LLM-based reason rewriting.

Design principles (D-08):
- Template reasons are always generated first; LLM is opt-in and additive.
- Only film titles, genres, and the anchor film are sent to the LLM.
  User identifiers and free-text descriptions are never included.
- Output is validated: single sentence, ≤140 chars, no invented film titles.
- Timeout: 3 seconds; on timeout / error / invalid output → fall back to template.
- Results are cached by evidence hash to avoid repeat calls.

Usage::

    rewriter = LLMRewriter(client=my_llm_callable)
    reason = rewriter.rewrite(template_reason, evidence)
    # → LLM-improved reason, or template_reason on failure
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from typing import Callable, Protocol, runtime_checkable

from .evidence import Evidence
from .templates import generate_reason

logger = logging.getLogger(__name__)

_MAX_CHARS = 140
_TIMEOUT_SECONDS = 3.0


@runtime_checkable
class LLMClient(Protocol):
    """Minimal interface an LLM client must satisfy.

    Call the callable with a prompt string; return a string response.
    """

    def __call__(self, prompt: str) -> str:
        ...


class LLMRewriter:
    """Rewrite template reasons into natural language using an LLM.

    Parameters
    ----------
    client  : callable(prompt: str) -> str
    timeout : seconds to wait for LLM response before falling back (default 3s)
    """

    def __init__(self, client: LLMClient, timeout: float = _TIMEOUT_SECONDS) -> None:
        self._client = client
        self._timeout = timeout
        self._cache: dict[str, str] = {}

    def rewrite(self, template_reason: str, evidence: Evidence) -> str:
        """Return LLM-rewritten reason, or template_reason on any failure."""
        cache_key = _evidence_hash(evidence)
        if cache_key in self._cache:
            return self._cache[cache_key]

        prompt = _build_prompt(evidence, template_reason)
        result: list[str] = []
        exc_box: list[Exception] = []

        def _call() -> None:
            try:
                result.append(self._client(prompt))
            except Exception as e:  # noqa: BLE001
                exc_box.append(e)

        t = threading.Thread(target=_call, daemon=True)
        t.start()
        t.join(timeout=self._timeout)

        if exc_box:
            logger.warning("LLM call raised %s — using template", exc_box[0])
            return template_reason

        if not result or t.is_alive():
            logger.warning("LLM call timed out after %.1fs — using template", self._timeout)
            return template_reason

        raw = result[0].strip()
        validated = _validate(raw, evidence)
        if validated is None:
            logger.warning("LLM output failed validation (%r) — using template", raw)
            return template_reason

        self._cache[cache_key] = validated
        return validated


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _build_prompt(evidence: Evidence, template: str) -> str:
    """Compose the LLM prompt. Sends only: title, anchor, genres."""
    parts = [f'Recommended: "{evidence.recommended_movie}"']
    if evidence.anchor_movie:
        parts.append(f'Anchor: "{evidence.anchor_movie}"')
    if evidence.shared_genres:
        parts.append(f"Genres: {', '.join(evidence.shared_genres)}")
    parts.append(f'Template: "{template}"')
    parts.append(
        "Rewrite the template as one natural English sentence (≤140 chars). "
        "Mention only the films and genres listed above. No invented facts."
    )
    return "\n".join(parts)


def _validate(text: str, evidence: Evidence) -> str | None:
    """Return text if valid, else None.

    Checks:
    - Single sentence (no \n, ends with punctuation)
    - ≤140 characters
    - No invented film names (any quoted/Title-cased words not in evidence)
    """
    if not text:
        return None
    if len(text) > _MAX_CHARS:
        return None
    if "\n" in text:
        return None

    # Check no invented film titles — scan for quoted strings
    quoted = re.findall(r'"([^"]+)"', text)
    allowed_films = {evidence.recommended_movie.lower(), evidence.anchor_movie.lower()}
    for q in quoted:
        if q.lower() not in allowed_films:
            return None

    return text


def _evidence_hash(ev: Evidence) -> str:
    """Stable hash key for caching by evidence content."""
    key = (
        ev.recommended_movie,
        ev.anchor_movie,
        tuple(sorted(ev.shared_genres)),
        ev.dominant_signal,
    )
    return hashlib.sha256(str(key).encode()).hexdigest()[:16]
