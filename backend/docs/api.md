# Matinee API

Base URL in development: `http://localhost:8000`  
The Vite dev server proxies `/api/*` → `http://localhost:8000/*` (prefix stripped).

---

## Auth & Sessions

Sessions are httpOnly cookies (`matinee_session`). No JWTs.

**CSRF** — every `POST`, `PUT`, `PATCH`, `DELETE` request must include:
```
X-Requested-With: matinee
```
Exceptions: `/auth/login` and `/auth/signup` (but sending the header there is harmless).

**Rate limits** (in-memory, per IP, 60-second sliding window):
| Tier | Limit |
|------|-------|
| `/auth/login`, `/auth/signup` | 10 req/min |
| Everything else | 120 req/min |

---

## Error format

All errors return JSON:
```json
{ "detail": "Human-readable message", "code": "snake_case_code", "fields": {"field": "msg"} }
```
`fields` is only present for validation errors.

| Code | Meaning |
|------|---------|
| `csrf_error` | Missing or wrong `X-Requested-With` header |
| `rate_limited` | Too many requests |
| `not_authenticated` | No session / expired session |
| `invalid_credentials` | Login failed (identical for unknown email and wrong password) |
| `conflict` | Duplicate email or username |
| `not_found` | Resource not found |
| `validation_error` | Request body failed validation |

---

## Endpoints

### Health

#### `GET /health`
No auth required.

**Response 200**
```json
{ "status": "ok" }
```

---

### Auth

#### `POST /auth/signup`
Create a new account and start a session.

**Body**
```json
{
  "display_name": "Alice",
  "username": "alice",
  "email": "alice@example.com",
  "password": "Secret1!"
}
```
- `username`: 3–30 chars, `[a-z0-9_]` only (lowercase enforced)
- `password`: 8–128 chars; must contain uppercase, digit, symbol

**Response 201** — `UserRead` + sets `matinee_session` cookie

---

#### `POST /auth/login`
**Body**
```json
{ "email": "alice@example.com", "password": "Secret1!" }
```

**Response 200** — `UserRead` + sets `matinee_session` cookie  
**Response 401** `invalid_credentials` — identical message for unknown email and wrong password

---

#### `DELETE /auth/logout`
Requires CSRF header.

**Response 204** — clears `matinee_session` cookie

---

#### `GET /auth/me`
Returns the authenticated user.

**Response 200** — `UserRead`  
**Response 401** `not_authenticated`

---

### Users

#### `GET /users/me`
Same as `GET /auth/me` but under the users namespace.

**Response 200** — `UserRead`

---

#### `PATCH /users/me`
Update display name, username, email, or password. All fields optional.

**Body** (all optional)
```json
{
  "display_name": "New Name",
  "username": "new_username",
  "email": "new@example.com",
  "current_password": "OldPass1!",
  "new_password": "NewPass1!"
}
```
- Changing email or password requires `current_password`
- Username must be unique; email must be unique

**Response 200** — `UserRead`

---

#### `DELETE /users/me`
Permanently delete the account. Cascades to all ratings, interactions, watchlist, profile.

**Body**
```json
{ "username": "alice", "password": "Secret1!" }
```

**Response 204**  
**Response 400** if username doesn't match  
**Response 401** if password is wrong

---

### Profile

#### `GET /users/me/profile`
**Response 200** — `ProfileFull`
```json
{
  "user_id": "uuid",
  "age_group": "25_34",
  "gender": "prefer_not_to_say",
  "occupation": "programmer",
  "genres": ["Sci-Fi", "Drama"],
  "description": "...",
  "favourite_movie_ids": [2571, 296]
}
```

---

#### `PUT /users/me/profile`
Full replacement (not partial).

**Body**
```json
{
  "age_group": "25_34",
  "gender": "prefer_not_to_say",
  "occupation": "programmer",
  "genres": ["Sci-Fi", "Drama"],
  "favourite_movie_ids": [2571, 296],
  "description": "Love slow cinema."
}
```
- `age_group`: one of `under_18`, `18_24`, `25_34`, `35_44`, `45_49`, `50_plus`
- `gender`: one of `prefer_not_to_say`, `female`, `male`
- `genres`: up to 12 from ML1M canonical list
- `favourite_movie_ids`: up to 5, must exist in the movies table

**Response 200** — `ProfileFull`  
**Response 404** if any `favourite_movie_ids` entry doesn't exist

---

### Movies

#### `GET /movies/{movie_id}`
**Response 200** — `MovieRead`
```json
{ "id": 2571, "title": "The Matrix", "year": 1999, "genres": ["Action", "Sci-Fi", "Thriller"] }
```

---

#### `GET /movies/search?q=matrix`
**Response 200** — `list[MovieRead]` (up to 20)

---

### Ratings

#### `PUT /ratings/{movie_id}`
Upsert — creates if absent, updates if present. Also logs a `rate` interaction.

**Body**
```json
{ "value": 4 }
```
`value`: integer 1–5

**Response 200** — `RatingRead`
```json
{
  "id": "uuid",
  "user_id": "uuid",
  "movie_id": 2571,
  "value": 4,
  "created_at": "...",
  "updated_at": "..."
}
```

---

#### `DELETE /ratings/{movie_id}`
**Response 204**  
**Response 404** if the user hasn't rated this movie

---

#### `GET /users/me/ratings?limit=50&offset=0`
**Response 200** — `list[RatingWithMovie]`
```json
[
  {
    "id": "uuid",
    "movie_id": 2571,
    "value": 4,
    "movie_title": "The Matrix",
    "movie_year": 1999,
    "movie_genres": ["Action", "Sci-Fi"],
    "poster_url": null,
    "created_at": "...",
    "updated_at": "..."
  }
]
```

---

### Interactions

#### `POST /interactions`
Record a user interaction (view, click, etc.). Deduplication is handled at the service layer — logging the same `(user, movie, type)` again is allowed and creates a new row.

**Body**
```json
{ "movie_id": 2571, "type": "view" }
```
`type`: one of `view`, `click`, `rate`, `watchlist`, `dismiss`

**Response 201**

---

### Recommendations

#### `GET /recommendations?limit=20`
Baseline recommender: genre overlap × log-popularity (ML1M `ratings.dat`), excluding already-rated and watchlisted movies.

**Response 200** — `list[RecommendationItem]`
```json
[
  { "id": 2571, "title": "The Matrix", "year": 1999, "genres": ["Action", "Sci-Fi"], "score": 1.42 }
]
```

---

### Watchlist

#### `GET /users/me/watchlist`
**Response 200** — `list[MovieSummary]`

---

#### `POST /users/me/watchlist/{movie_id}`
**Response 201** — `{ "movie_id": 2571 }`  
**Response 404** if movie doesn't exist  
**Response 409** if already in watchlist

---

#### `DELETE /users/me/watchlist/{movie_id}`
**Response 204**  
**Response 404** if not in watchlist

---

### Export

#### `GET /users/me/export`
Download all user data as JSON.

**Response 200**
```json
{
  "user": { "id": "...", "display_name": "...", "username": "...", "email": "...", "created_at": "..." },
  "profile": { "age_group": "...", "genres": [...], "favourite_movie_ids": [...], ... },
  "ratings": [{ "movie_id": 2571, "value": 4, "created_at": "...", "updated_at": "..." }],
  "watchlist": [{ "movie_id": 2571, "added_at": "..." }],
  "interactions": [{ "movie_id": 2571, "type": "view", "value": null, "created_at": "..." }]
}
```

---

### Contact

#### `POST /contact`
Submit a contact form message. Requires auth. Includes a honeypot field (`website`) that must be empty.

**Body**
```json
{
  "name": "Alice",
  "email": "alice@example.com",
  "topic": "General",
  "message": "Hello!"
}
```

**Response 201**

---

## Running locally

```bash
# Backend (from backend/)
pip install -r ../requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
# → http://localhost:8000
# → http://localhost:8000/docs  (Swagger UI, dev only)

# Frontend (from frontend/)
npm install
npm run dev
# → http://localhost:5173  (proxies /api/* to backend)
```

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./dev.db` | Database connection string |
| `ENV` | `dev` | `dev` or `prod` — controls cookie Secure flag and docs |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins |

## Security decisions

- **No JWTs** — httpOnly cookie sessions only. Raw token never stored; only SHA-256 hex digest.
- **Argon2id** passwords via argon2-cffi (no passlib).
- **CSRF** via `X-Requested-With: matinee` on all mutations. Exempt: login, signup.
- **Identical login errors** — unknown email and wrong password return the same message and code to prevent user enumeration. The dummy hash `verify_dummy()` is called even when the email is not found, equalising response time.
- **Password policy**: 8–128 chars, uppercase + digit + symbol required.
- **No secrets in repo** — `.env`, `*.db`, and ML dataset files are gitignored.
