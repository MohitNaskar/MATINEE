# Database Layer — Matinee

## Commands (run from `backend/`)

```bash
# Apply all migrations
alembic upgrade head

# Seed movies from MovieLens 1M
python -m scripts.seed_movies

# Run tests (in-memory SQLite, no DB needed)
pytest
```

---

## ERD

```mermaid
erDiagram
    movies {
        int id PK
        string title
        int year
        json genres
        text plot
        string poster_path
        string imdb_id
        int tmdb_id
    }

    users {
        uuid id PK
        string display_name
        string username
        string email
        string password_hash
        bool profile_complete
        datetime created_at
    }

    profiles {
        uuid user_id PK,FK
        string age_group
        string gender
        string occupation
        json genres
        string description
    }

    profile_favourites {
        uuid user_id PK,FK
        int movie_id PK,FK
    }

    ratings {
        uuid id PK
        uuid user_id FK
        int movie_id FK
        smallint value
        datetime created_at
        datetime updated_at
    }

    interactions {
        bigint id PK
        uuid user_id FK
        int movie_id FK
        string type
        smallint value
        datetime created_at
    }

    watchlist {
        uuid user_id PK,FK
        int movie_id PK,FK
        datetime added_at
    }

    sessions {
        uuid id PK
        uuid user_id FK
        string token_hash
        datetime created_at
        datetime expires_at
        datetime last_used_at
        string user_agent
    }

    contact_messages {
        uuid id PK
        string name
        string email
        string topic
        string message
        datetime created_at
    }

    users ||--o| profiles : "has"
    users ||--o{ profile_favourites : "favourites"
    movies ||--o{ profile_favourites : "favourited by"
    users ||--o{ ratings : "rates"
    movies ||--o{ ratings : "rated by"
    users ||--o{ interactions : "logs"
    movies ||--o{ interactions : "has events"
    users ||--o{ watchlist : "watchlists"
    movies ||--o{ watchlist : "in watchlists"
    users ||--o{ sessions : "has sessions"
```

---

## Decisions

### Genres table: not created
Genres are stored as a `JSON` array column on `movies` and `profiles`.  The 18
canonical MovieLens genres are listed in `app/constants.py` and validated by
Pydantic.  A separate genres table would add a join to every query without
benefit—genres are static and few enough to live in a constant.

### Watchlist: separate table
`watchlist` is the source of truth for a user's current watch-later list.  The
`interactions` table is an *append-only* event log and must not be mutated; a
DELETE from interactions would corrupt the training signal.  Keeping watchlist
state in its own table makes reads simple and removals clean.

### MovieLens users / ratings are training data only
The 6,040 MovieLens users and their 1M ratings live in the `data/ml-1m/` files
and are **never imported** into `users`, `ratings`, or `interactions`.  Model
training reads directly from the files or a parquet copy.  Mixing training data
with app data would pollute auth, analytics, and GDPR-scoped deletion.

### UUID primary keys for all app entities
Using `sqlalchemy.Uuid` with `default=uuid.uuid4` avoids enumerable integer IDs
in URLs and simplifies future sharding.  Movie IDs are an exception—they are
already integer (MovieLens movie_id) and must match the ML dataset.

### Case-insensitive uniqueness on username / email (Postgres only at DB level)
Postgres gets `UNIQUE INDEX … ON lower(column)` and a `CHECK` constraint with
`~` regex.  SQLite (dev + tests) can't do expression indexes—the service layer
must run a `SELECT … WHERE lower(username) = lower(?)` before every insert.
Pydantic validators enforce the format constraint on all dialects.

### BigInteger for interactions.id
`interactions` is an append-only event log that could accumulate tens of
millions of rows.  Postgres gets `BIGSERIAL`; SQLite gets `INTEGER` via
`.with_variant(Integer, "sqlite")` so SQLite's native rowid autoincrement works
correctly.

### Password hashing: Argon2id via argon2-cffi
Library defaults (time_cost=3, memory_cost=65536 KiB, parallelism=4).  These
fit a 512 MiB free-tier host while remaining well above OWASP minimums.  `passlib`
and `python-jose` are explicitly excluded—argon2-cffi is maintained directly and
ships pre-built binaries; python-jose is unmaintained as of 2024.

### No JWTs — server-side sessions
Sessions are stored in the `sessions` table.  The raw token (URL-safe base64,
32 bytes) is returned once to the client as an httpOnly cookie and **never
stored**.  Only its sha256 hex digest is persisted.  This eliminates token
leakage via database reads and allows instant revocation.

### render_as_batch=True for Alembic
SQLite does not support `ALTER TABLE … ADD CONSTRAINT` or column type changes.
`render_as_batch=True` in `env.py` makes Alembic use the create-copy-drop
strategy on SQLite while generating normal `ALTER TABLE` statements on Postgres.

---

## Password Policy

Single source of truth in `app/constants.py` / `app/security.py`.

| Rule | Requirement |
|------|-------------|
| Length | 8–128 characters |
| Uppercase | At least 1 `A-Z` |
| Digit | At least 1 `0-9` |
| Symbol | At least 1 character that is not a letter, digit, or whitespace |

Regex: `^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9\s]).{8,128}$`

Frontend-ready error messages:

- `"Use at least 8 characters"`
- `"Use at most 128 characters"`
- `"Add at least one capital letter"`
- `"Add at least one digit"`
- `"Add at least one symbol (e.g. ! @ # $)"`

---

## Indexes

| Table | Index | Purpose |
|-------|-------|---------|
| `movies` | `ix_movies_year` | Filter / sort by release year |
| `movies` | `ix_movies_genres_gin` *(Postgres only)* | Array containment `@>` queries |
| `users` | `uq_users_username_lower` *(Postgres only)* | Case-insensitive unique username |
| `users` | `uq_users_email_lower` *(Postgres only)* | Case-insensitive unique email |
| `ratings` | `ix_ratings_user_updated` | Per-user rating history sorted by recency |
| `ratings` | `ix_ratings_movie` | Aggregate stats per movie |
| `interactions` | `ix_interactions_user_created` | Per-user event feed |
| `interactions` | `ix_interactions_movie_type` | Per-movie event counts by type |
| `sessions` | `ix_sessions_token_hash` | O(1) session lookup on each request |
| `sessions` | `ix_sessions_expires_at` | Garbage-collect expired sessions |
