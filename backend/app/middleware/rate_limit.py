"""In-memory sliding-window rate limiter (single-instance only).

Default: 120 requests / 60 s per IP.
Auth endpoints (/auth/login, /auth/signup): 10 requests / 60 s per IP.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_WINDOW = 60.0  # seconds

# (limit, paths_prefix) — first match wins
_TIERS: list[tuple[int, str]] = [
    (10, "/auth/login"),
    (10, "/auth/signup"),
    (120, ""),  # catch-all
]


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self._store: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _get_limit(self, path: str) -> int:
        for limit, prefix in _TIERS:
            if prefix == "" or path.startswith(prefix):
                return limit
        return 120

    def _client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next) -> Response:
        ip = self._client_ip(request)
        path = request.url.path
        limit = self._get_limit(path)
        key = f"{ip}:{limit}"
        now = time.monotonic()
        cutoff = now - _WINDOW

        with self._lock:
            dq = self._store[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests", "code": "rate_limited"},
                    headers={"Retry-After": str(int(_WINDOW))},
                )
            dq.append(now)

        return await call_next(request)
