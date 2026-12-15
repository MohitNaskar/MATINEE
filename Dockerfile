# Build context: repo root — run from the monorepo root:
#   docker build --platform linux/amd64 -t ghcr.io/mohitnaskar/matinee-api:latest .
#
# --platform linux/amd64 is required on Apple Silicon Macs; Render runs x86_64.
#
# Directory layout inside the container mirrors the repo:
#   /app/backend/   ← FastAPI application
#   /app/ml/src/    ← matinee_ml package (imported lazily at runtime)
#   /app/ml/artifacts/v1/  ← trained bundle (not in git; must be present locally)
#
# Render sets $PORT at deploy time; default 8000 for local testing.

FROM --platform=linux/amd64 python:3.12-slim

RUN useradd --create-home --uid 1000 matinee

WORKDIR /app

# libgomp1: OpenMP runtime required by LightGBM (not present in python:slim)
# libgfortran5: required by scipy/numpy BLAS routines
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libgfortran5 \
    && rm -rf /var/lib/apt/lists/*

# Install serving-only dependencies (no torch / sentence-transformers / mlflow)
COPY requirements-deploy.txt /tmp/requirements-deploy.txt
RUN pip install --no-cache-dir -r /tmp/requirements-deploy.txt

# Backend application source
COPY backend/ ./backend/

# ML package source (imported via sys.path at runtime by backend/app/services/recommender.py)
COPY ml/src/ ./ml/src/

# Trained serving bundle (103 MB; encoder.onnx skipped in RAM via ML_SKIP_ONNX=true)
COPY ml/artifacts/v1/ ./ml/artifacts/v1/

# backend/ is the Python package root (contains app/)
ENV PYTHONPATH=/app/backend

# Bundle path — matches the default in config.py but made explicit for clarity
ENV ML_BUNDLE_DIR=/app/ml/artifacts/v1

# Skip loading encoder.onnx into RAM (~186 MB saving) — it is not used in the
# hot recommendation path (pre-computed embeddings are used instead).
ENV ML_SKIP_ONNX=true

USER matinee
WORKDIR /app/backend

EXPOSE 8000

# Run migrations then start the API server.
# alembic.ini lives in backend/ so this works from WORKDIR /app/backend.
CMD alembic upgrade head && \
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
