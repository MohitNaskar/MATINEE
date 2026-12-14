# Matinée

A full-stack movie recommendation web app powered by a three-stage ML pipeline: ALS collaborative filtering + content embeddings + LightGBM reranking.

## How the recommender works

When a user asks for recommendations:

1. **Retrieval** — ALS fold-in computes personalised scores from the user's rating/favourites history. Sentence-transformer embeddings (via FAISS) add content-based scores. The top-200 candidates from each source are merged into a union of ~400 films.

2. **Reranking** — A LightGBM LambdaRank model scores each candidate using 15 features: ALS score, content score, rank signals, item popularity/rating/genre-count, and user profile features. The top 50 are reranked into the final list.

3. **Explanations** — Each recommendation gets a template-based reason ("Because you liked *X*: shares Action, Sci-Fi.") derived from the highest-similarity seed film and shared genres.

**Cold start:** New users with zero interactions receive demographic popularity (age-group × gender). With ≥1 seed film, ALS fold-in kicks in analytically without retraining.

## Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React + TypeScript |
| Backend | FastAPI + SQLAlchemy + PostgreSQL |
| ML training | Python, implicit (ALS), sentence-transformers, LightGBM, MLflow |
| ML serving | numpy, faiss, lightgbm, onnxruntime — no torch at runtime |

## Project layout

```
matinee/
├── backend/        FastAPI app, models, auth, DB migrations
├── frontend/       React app
└── ml/             ML pipeline (see ml/README.md)
    ├── src/        matinee_ml package
    ├── scripts/    train, export
    ├── artifacts/  serving bundle (not committed)
    └── docs/       model card, architecture decisions
```

## Preparing and training

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Download MovieLens 1M and place under ml/data/ml-1m/
#    (ratings.dat, movies.dat, users.dat)

# 3. Train the full pipeline
cd ml
python scripts/train.py              # ALS + content FAISS index
python scripts/train_reranker.py     # LightGBM LambdaRank reranker
python scripts/export_onnx.py        # Export text encoder to ONNX
python scripts/export_bundle.py      # Assemble ml/artifacts/v1/
```

## Running tests

```bash
# ML tests (bundle + recommender — LGB loaded before ONNX)
python -m pytest ml/tests/ --ignore=ml/tests/test_phase7_onnx.py -q

# ONNX encoder tests (must be separate to avoid OpenMP conflict)
python -m pytest ml/tests/test_phase7_onnx.py -q

# Backend tests
python -m pytest backend/tests/ -q
```

## Starting the app

```bash
# Backend
cd backend && uvicorn app.main:app --reload

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
```

The backend auto-loads `ml/artifacts/v1/` on startup. Set `ML_BUNDLE_DIR=/path/to/bundle` to override.

## Evaluation summary (val split, full-catalogue ranking)

| Model | NDCG@10 | Recall@10 | Hit@10 |
|-------|---------|-----------|--------|
| Popularity baseline | 0.057 | 0.047 | 0.256 |
| Item-CF Cosine (best baseline) | 0.091 | 0.090 | 0.374 |
| ALS stage-1 retrieval | 0.051 | 0.067 | 0.262 |
| ALS + Content + LGB (full pipeline) | *eval run pending* | — | — |

Cold-start hit@10 reaches 0.75 with just 5 seed films.

See [ml/docs/model_card.md](ml/docs/model_card.md) for full metrics with 95% confidence intervals.
