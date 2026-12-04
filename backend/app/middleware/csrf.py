"""CSRF protection: require X-Requested-With: matinee on state-changing requests."""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_CSRF_HEADER = "X-Requested-With"
_CSRF_VALUE = "matinee"


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in _SAFE_METHODS:
            value = request.headers.get(_CSRF_HEADER, "")
            if value.lower() != _CSRF_VALUE.lower():
                return JSONResponse(
                    status_code=403,
                    content={"detail": "CSRF check failed", "code": "csrf_error"},
                )
        return await call_next(request)
