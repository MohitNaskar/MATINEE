"""Unified error format and exception handlers."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Error code constants
NOT_AUTHENTICATED = "not_authenticated"
FORBIDDEN = "forbidden"
NOT_FOUND = "not_found"
CONFLICT = "conflict"
INVALID_CREDENTIALS = "invalid_credentials"
RATE_LIMITED = "rate_limited"
CSRF_ERROR = "csrf_error"
VALIDATION_ERROR = "validation_error"


class AppError(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str, fields: dict[str, str] | None = None):
        super().__init__(status_code=status_code, detail=detail)
        self.code = code
        self.fields = fields or {}


def _make_body(detail: str, code: str, fields: dict[str, str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"detail": detail, "code": code}
    if fields:
        body["fields"] = fields
    return body


async def app_exc_handler(request: Request, exc: AppError) -> JSONResponse:
    headers = getattr(exc, "headers", None) or {}
    return JSONResponse(
        status_code=exc.status_code,
        content=_make_body(exc.detail, exc.code, exc.fields or None),
        headers=headers,
    )


async def validation_exc_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields: dict[str, str] = {}
    for error in exc.errors():
        loc = error.get("loc", [])
        field = str(loc[-1]) if loc else "body"
        if field == "body":
            field = str(loc[-2]) if len(loc) >= 2 else "body"
        msg = error.get("msg", "Invalid value")
        # Clean up pydantic v2 messages like "Value error, ..."
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        fields[field] = msg
    detail = "Validation error"
    if fields:
        detail = "; ".join(f"{k}: {v}" for k, v in fields.items())
    return JSONResponse(
        status_code=422,
        content=_make_body(detail, VALIDATION_ERROR, fields),
    )
