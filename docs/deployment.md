# Matinée — Deployment Guide

Free-tier deployment: **Vercel Hobby** (frontend) + **Render free web service** (backend API + ML) + **Neon free Postgres** (database).

---

## Architecture

```
Browser
  │
  ├─ HTTPS → matinee.vercel.app          (Vercel — static SPA)
  │           │
  │           └─ /api/* rewrite ──────→  matinee-api.onrender.com   (Render)
  │                                            │
  │                                            └─ postgresql://...   (Neon)
```

All API calls from the frontend are relative (`/api/auth/me`, etc.). Vercel edge rewrites them to your Render backend, stripping the `/api` prefix. The browser sees everything as same-origin so session cookies work without CORS-cookie complexity.

**Cold-start note:** Render's free tier spins down the backend after 15 minutes of inactivity. The first request after spin-down takes 15–30 seconds (Python startup + ML bundle load). A "Waking up the server…" banner appears in the app after 3 seconds of pending first request.

---

## Prerequisites

- Docker Desktop (or Docker CLI) installed locally
- GitHub account with a public repository containing this monorepo
- `git` CLI and `gh` CLI (optional but helpful)

---

## Step 1 — Build and push the Docker image

The ML bundle (`ml/artifacts/v1/`, 103 MB) is not in git, so Render cannot build from your GitHub repo. Build the image locally and push it to GitHub Container Registry (GHCR), which is free for public images.

**1a. Enable GHCR for your GitHub account**

Go to your GitHub profile → Settings → Developer settings → Personal access tokens → Generate new token (classic). Select scopes: `write:packages`, `read:packages`, `delete:packages`. Copy the token.

**1b. Log in to GHCR**

```bash
echo YOUR_GITHUB_TOKEN | docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
```

**1c. Build the image** (from the repo root — the directory containing `Dockerfile`)

```bash
cd /path/to/MATINÈE

docker build -t ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest .
```

This takes 5–10 minutes on first build (downloading Python + pip packages). The resulting image is ~1.5 GB.

**1d. Push to GHCR**

```bash
docker push ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest
```

**1e. Make the image public**

Go to `github.com/YOUR_GITHUB_USERNAME` → Packages → `matinee-api` → Package settings → Change visibility → Public.

Render needs to pull the image. Making it public avoids configuring registry credentials on Render.

---

## Step 2 — Set up Neon Postgres

1. Go to [neon.tech](https://neon.tech) and sign up (free, no credit card).
2. Click **Create a project**. Choose any region close to your Render service (e.g. US East).
3. Neon creates a database called `neondb` automatically.
4. On the project dashboard, click **Connection string** → **psycopg2** → copy the full string. It looks like:

   ```
   postgresql://neondb_owner:PASS@ep-adj-noun-123456.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```

   Save this — you'll need it in Step 3.

---

## Step 3 — Deploy to Render

1. Go to [render.com](https://render.com) and sign up (free, no credit card).
2. Click **New** → **Web Service**.
3. Choose **Deploy an existing image from a registry**.
4. Image URL: `ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest`
5. Name the service (e.g. `matinee-api`). The slug becomes your Render URL: `matinee-api.onrender.com`.
6. Plan: **Free**.
7. Under **Environment Variables**, add:

   | Key | Value |
   |-----|-------|
   | `ENV` | `prod` |
   | `DATABASE_URL` | *(paste Neon connection string from Step 2)* |
   | `ML_BUNDLE_DIR` | `/app/ml/artifacts/v1` |
   | `ML_SKIP_ONNX` | `true` |
   | `LLM_EXPLANATIONS` | `false` |
   | `SESSION_TTL_DAYS` | `30` |
   | `TMDB_IMAGE_BASE` | `https://image.tmdb.org/t/p/` |
   | `POSTER_SIZE` | `w342` |
   | `ALLOWED_ORIGINS` | *(leave blank for now — fill in after Step 4)* |

8. Click **Create Web Service**. Wait for the first deploy to complete (5–10 min).
9. Test the health endpoint: `https://matinee-api.onrender.com/health` → should return `{"status":"ok"}`.

---

## Step 4 — Deploy to Vercel

1. Go to [vercel.com](https://vercel.com) and sign up (free, no credit card). Connect your GitHub account.
2. Click **Add New Project** → import your GitHub repo.
3. Configure the project:
   - **Framework Preset**: Vite
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
4. Environment variables to add in the Vercel dashboard (not in files — these are build-time):
   | Key | Value |
   |-----|-------|
   | `VITE_USE_MOCK` | `false` |
5. Click **Deploy**.
6. After deploy succeeds, note your deployment URL (e.g. `https://matinee-your-name.vercel.app` or a custom domain if you add one).

---

## Step 5 — Wire the two services together

**5a. Update `frontend/vercel.json` with your Render URL**

Open [frontend/vercel.json](../frontend/vercel.json) in your editor and replace `REPLACE_WITH_RENDER_SLUG` with your actual Render service slug:

```json
{
  "rewrites": [
    {
      "source": "/api/(.*)",
      "destination": "https://matinee-api.onrender.com/$1"
    },
    {
      "source": "/(.*)",
      "destination": "/index.html"
    }
  ]
}
```

Commit and push — Vercel redeploys automatically.

**5b. Update `ALLOWED_ORIGINS` on Render**

In the Render dashboard for `matinee-api` → Environment:

| Key | Value |
|-----|-------|
| `ALLOWED_ORIGINS` | `https://matinee-your-name.vercel.app` |

If you have multiple preview URLs or a custom domain, comma-separate them:
`https://matinee-your-name.vercel.app,https://www.yourdomain.com`

Click **Save** — Render redeploys automatically.

---

## Step 6 — Run migrations

Alembic runs automatically inside the Docker `CMD` on every container start:

```
alembic upgrade head && uvicorn ...
```

If you need to run migrations manually (e.g. to verify before deploying):

```bash
# From your local machine with the Neon DATABASE_URL set:
DATABASE_URL="postgresql://..." alembic upgrade head
```

Or via Render's Shell (dashboard → your service → Shell):

```bash
cd /app/backend && alembic upgrade head
```

---

## Step 7 — Smoke test

Run these after every new deploy to verify end-to-end connectivity:

```bash
BACKEND=https://matinee-api.onrender.com
FRONTEND=https://matinee-your-name.vercel.app

# 1. Backend health
curl -sf "$BACKEND/health" | python3 -m json.tool
# Expected: {"status":"ok"}

# 2. Frontend loads (200 OK + HTML)
curl -sI "$FRONTEND" | head -3

# 3. API proxy works through Vercel (401 is correct — not logged in)
curl -sI "$FRONTEND/api/auth/me" | head -3
# Expected: HTTP/2 401 (not 404 or 502)

# 4. Manual login + recommendation (replace with real credentials)
curl -s -c /tmp/cookies.txt -X POST "$BACKEND/auth/login" \
  -H "Content-Type: application/json" \
  -H "X-Requested-With: matinee" \
  -d '{"email":"alice@example.com","password":"DemoPass1!"}' | python3 -m json.tool

curl -s -b /tmp/cookies.txt "$BACKEND/recommendations?limit=5" | python3 -m json.tool
```

---

## Updating the deployment

After making code changes:

```bash
# Rebuild and push (from repo root)
docker build -t ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest .
docker push ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest

# Trigger Render redeploy
# Option A: In Render dashboard → Manual Deploy → Deploy latest image
# Option B: Render webhooks (configure in service settings)
```

Frontend updates deploy automatically when you push to your GitHub repo (Vercel watches the repo).

---

## Memory budget (Render free — 512 MB)

| Component | Approx. RSS |
|---|---|
| Python 3.12-slim + FastAPI + SQLAlchemy + auth | ~100 MB |
| NumPy + SciPy + FAISS + bundle arrays | ~90 MB |
| Pandas (evidence building) | ~55 MB |
| LightGBM (ranker) | ~50 MB |
| ONNX Runtime + encoder.onnx | ~186 MB ← skipped by `ML_SKIP_ONNX=true` |
| **Total with skip** | **~295 MB** ✓ |
| Headroom | ~217 MB |

The encoder is loaded (and checksummed) but its C++ runtime and model weights are **not** mapped into RAM when `ML_SKIP_ONNX=true`. The recommendation and similar-films paths use pre-computed embeddings stored in `embeddings.npy`, so encoder inference is not needed at serving time.

---

## Free tier limits

| Service | Limit | Notes |
|---|---|---|
| Render web service | 512 MB RAM, 0.1 vCPU, spins down after 15 min idle | First request after idle: 15–30 s |
| Neon Postgres | 1 GB storage, 5 min idle suspend | Connection wakes DB in 1–3 s; `connect_timeout=10` handles this |
| Vercel Hobby | 100 GB bandwidth / mo, 6000 build-minutes / mo | Easily sufficient for a demo app |
| GHCR public image | Unlimited pulls | Must be a public package |

---

## Troubleshooting

**502 Bad Gateway on `/api/*` from Vercel**
- Render service may be spun down. Wait 30 s and retry.
- Check `REPLACE_WITH_RENDER_SLUG` in `frontend/vercel.json` was replaced with the real slug.
- Verify Render service is running: `curl https://matinee-api.onrender.com/health`.

**403 CORS error in browser console**
- `ALLOWED_ORIGINS` on Render does not include your Vercel URL.
- Update the env var on Render and redeploy.

**`alembic upgrade head` fails at startup**
- Neon DB is suspended. Wait 5 s and redeploy (the next start will succeed).
- Verify `DATABASE_URL` is set correctly in Render env vars.

**OOM kill on Render (exit code 137)**
- `ML_SKIP_ONNX=true` must be set. Verify in Render env vars.
- Check the Render logs for which process caused the OOM.

**ML recommendations return stub / fallback data**
- Bundle failed to load. Check Render logs for `ML bundle not available`.
- Verify `ML_BUNDLE_DIR=/app/ml/artifacts/v1` is set.
- Verify the Docker image was built after the bundle was generated: `docker run --rm ghcr.io/YOUR_GITHUB_USERNAME/matinee-api:latest ls /app/ml/artifacts/v1/`.
