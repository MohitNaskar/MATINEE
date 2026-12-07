"""FastAPI application entry point."""
from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.errors import AppError, app_exc_handler, validation_exc_handler
from app.middleware import CSRFMiddleware, RateLimitMiddleware
from app.routers import (
    auth_router,
    contact_router,
    health_router,
    interactions_router,
    movies_router,
    profile_router,
    ratings_router,
    recommendations_router,
    users_router,
    watchlist_router,
)

app = FastAPI(
    title="Matinee API",
    version="0.1.0",
    docs_url="/docs" if config.IS_DEV else None,
    redoc_url="/redoc" if config.IS_DEV else None,
)

# CORS — must be added before CSRF/rate-limit so pre-flight OPTIONS bypasses them
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(CSRFMiddleware)
app.add_middleware(RateLimitMiddleware)

# Custom exception handlers
app.add_exception_handler(AppError, app_exc_handler)
app.add_exception_handler(RequestValidationError, validation_exc_handler)

# Routers
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(profile_router)
app.include_router(movies_router)
app.include_router(ratings_router)
app.include_router(interactions_router)
app.include_router(recommendations_router)
app.include_router(contact_router)
app.include_router(watchlist_router)
