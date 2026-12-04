---
title: Matinee
emoji: 🎬
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# Matinee — Backend

FastAPI backend for the Matinee movie recommender.

> **Free Spaces sleep when idle.** The first request after a cold start may take
> 15–30 seconds. The frontend shows a "Waking up…" banner automatically.

## Stack

- **FastAPI** + **Uvicorn**
- **SQLAlchemy 2.0** (synchronous), **Alembic** migrations
- **PostgreSQL** (production, required) / **SQLite** (dev & tests)
- **argon2-cffi** password hashing (Argon2id)
- httpOnly cookie sessions, CSRF protection, in-memory rate limiting

## Space secrets to set

| Secret | Description |
|--------|-------------|
| `DATABASE_URL` | `postgresql+psycopg2://user:pass@host/db` |
| `ENV` | `prod` |
| `ALLOWED_ORIGINS` | Your frontend URL, e.g. `https://your-space.hf.space` |
| `TMDB_READ_TOKEN` | TMDB API v4 Bearer read token (for enrichment script only) |
| `SESSION_TTL_DAYS` | Optional; defaults to `30` |

> **Note:** SQLite files on a free Hugging Face Space are not durable — they
> are reset on every restart. Use PostgreSQL (e.g. Railway, Neon, Supabase free tier).

## Before first deploy

1. Run migrations locally against your production DB:
   ```bash
   DATABASE_URL=postgresql://... alembic upgrade head
   ```
2. Seed movies:
   ```bash
   DATABASE_URL=postgresql://... python -m scripts.seed_movies
   ```
3. (Optional) Enrich with TMDB metadata:
   ```bash
   DATABASE_URL=postgresql://... TMDB_READ_TOKEN=... python -m scripts.enrich_tmdb
   ```
4. Push to Hugging Face — the Dockerfile runs `alembic upgrade head` at start.

## Quick start (local dev)

```bash
# 1. Install dependencies (from repo root)
pip install -r requirements.txt

# 2. Run migrations
cd backend/
alembic upgrade head

# 3. Seed movies
python -m scripts.seed_movies

# 4. (Optional) Seed demo data
python scripts/dev_data.py

# 5. Run the server
uvicorn app.main:app --reload --port 8000
# API:   http://localhost:8000
# Docs:  http://localhost:8000/docs  (dev only)

# 6. Run the frontend (separate terminal)
cd ../frontend && npm install && npm run dev
```

## Running tests

```bash
# From backend/
python -m pytest tests/ -q
```

## Project layout

```
backend/
├── alembic/            Migrations
├── app/
│   ├── config.py       Env-var config (DATABASE_URL, ENV, TMDB_*, ...)
│   ├── constants.py    ML1M genres, age groups, occupations, password policy
│   ├── dependencies.py get_current_user / get_optional_user
│   ├── errors.py       AppError + exception handlers
│   ├── security.py     Argon2id, session token creation
│   ├── db/             engine, session, Base
│   ├── middleware/     CSRFMiddleware, RateLimitMiddleware
│   ├── models/         SQLAlchemy ORM models (9 tables)
│   ├── routers/        10 routers → 23 endpoints
│   ├── schemas/        Pydantic v2 schemas
│   └── services/       session_service, Recommender Protocol + StubRecommender
├── data/
│   └── ml-1m/          MovieLens 1M dataset (gitignored)
├── docs/
│   ├── api.md          Full API reference
│   └── database.md     DB schema & design notes
├── scripts/
│   ├── dev_data.py     Seed demo user (dev only)
│   ├── enrich_tmdb.py  Batch TMDB enrichment (offline, never called on requests)
│   ├── seed_movies.py  Seed movies table from ML1M
│   └── smoke.py        End-to-end smoke test against a running server
└── tests/
    ├── conftest.py          Shared fixtures (SAVEPOINT isolation)
    ├── test_models.py
    ├── test_schemas.py
    ├── test_security.py
    ├── test_seed.py
    ├── test_api.py          API endpoint tests (TestClient)
    ├── test_contract.py     Checks all frontend-required routes exist
    ├── test_tmdb_script.py  Unit tests for enrich_tmdb (mocked HTTP)
    └── test_recommender_contract.py  Recommender Protocol contract tests
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./dev.db` | DB connection string |
| `ENV` | `dev` | `dev` or `prod` — controls cookie Secure flag and /docs |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins |
| `SESSION_TTL_DAYS` | `30` | Session lifetime in days |
| `TMDB_READ_TOKEN` | — | TMDB API Bearer token (enrichment script only) |
| `TMDB_IMAGE_BASE` | `https://image.tmdb.org/t/p/` | TMDB image CDN base |
| `POSTER_SIZE` | `w342` | TMDB poster size path segment |

## Smoke test (against a running server)

```bash
uvicorn app.main:app &
python scripts/smoke.py
# BASE_URL=http://localhost:8000 python scripts/smoke.py
```

See [docs/api.md](docs/api.md) for full API documentation.
