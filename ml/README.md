# Matinée ML

End-to-end movie recommendation pipeline for the Matinée web app. Runs on the MovieLens 1M dataset and serves recommendations through a FastAPI backend.

**Docs:** [Model card](docs/model_card.md) · [Architecture decisions](docs/decisions.md) · [EDA findings](docs/eda_findings.md)

## Quick start

```bash
# Install dependencies (requires conda or venv with Python 3.11+)
pip install -r requirements.txt

# Run the full pipeline in order:
python scripts/train.py                # Phase 2+3: ALS + content index
python scripts/train_reranker.py       # Phase 5: LightGBM reranker
python scripts/export_onnx.py          # Phase 7: ONNX text encoder
python scripts/export_bundle.py        # Phase 9: assemble serving bundle → artifacts/v1/

# Run all tests
python -m pytest tests/ -q
```

The backend will auto-load `artifacts/v1/` when it starts. Set `ML_BUNDLE_DIR` to override.

## Directory layout

```
ml/
├── src/matinee_ml/        importable package
│   ├── data/              loaders, splits, IdMapping
│   ├── models/            ALSRanker, ContentIndex, ColdStartRanker, LGBMReranker
│   ├── explain/           Evidence, templates, LLMRewriter
│   ├── serving/           MLRecommender (implements backend Protocol)
│   ├── features.py        15-column feature matrix for reranker
│   ├── bundle.py          load_bundle() — serving-safe, no torch/implicit
│   └── eval/              rank_items, NDCG, recall, hit-rate
├── scripts/
│   ├── train.py           train ALS + build FAISS content index
│   ├── train_reranker.py  train LightGBM LambdaRank reranker
│   ├── export_onnx.py     export sentence-transformers → ONNX
│   └── export_bundle.py   assemble artifacts/v1/ from data/processed/
├── tests/                 83 ML tests + 29 integration tests
├── artifacts/v1/          serving bundle (108 MB, not committed)
├── data/processed/        training outputs (not committed)
├── docs/
│   ├── decisions.md       architecture decision log (D-01 … D-11)
│   └── eda_findings.md    dataset findings
└── docs/model_card.md     model card (also: decisions.md, eda_findings.md)
```

## Pipeline phases

| Phase | Script / module | Output |
|-------|----------------|--------|
| 0 | `data/loader.py` | Raw ML1M DataFrames |
| 1 | `data/splits.py` | warm_train / warm_val / warm_test / cold splits |
| 2 | `scripts/train.py` → `models/als.py` | `als_factors.npz` (128-d, 20 iterations) |
| 3 | `scripts/train.py` → `models/content.py` | `content_index.faiss` + `content_index_embeddings.npy` |
| 4 | `models/candidate_union.py` | ALS top-200 ∪ content top-200 per user |
| 5 | `scripts/train_reranker.py` | `reranker.pkl` (LGB LambdaRank, 15 features) |
| 6 | `models/cold_start.py` | ALS fold-in + demographic popularity fallback |
| 7 | `scripts/export_onnx.py` | `encoder.onnx` + `tokenizer.json` |
| 8 | `explain/` | Evidence + template reasons + optional LLM rewriter |
| 9 | `scripts/export_bundle.py` | `artifacts/v1/` (14 files, 108 MB) |
| 10 | `serving/recommender.py` | `MLRecommender` wired into backend |

## Running individual scripts

```bash
# Train ALS (factors=128, alpha=40, reg=0.01, 20 iterations)
python scripts/train.py

# Train reranker (loads ALS + content index from data/processed/)
python scripts/train_reranker.py

# Export ONNX encoder (requires sentence-transformers; not needed at serving time)
python scripts/export_onnx.py

# Export serving bundle (re-runs checksums; safe to re-run after any change)
python scripts/export_bundle.py

# Override directories:
python scripts/export_bundle.py \
    --processed-dir data/processed \
    --out-dir artifacts/v1 \
    --version 1
```

## Running tests

```bash
# Bundle + recommender tests (phases 1-6, 8-10) — load LGB before ONNX
python -m pytest tests/ -q --ignore=tests/test_phase7_onnx.py

# ONNX encoder tests separately (loads ONNX Runtime; must not share a process
# with bundle tests to avoid an OpenMP thread-pool conflict with LightGBM)
python -m pytest tests/test_phase7_onnx.py -q
```

**Why two invocations?** LightGBM and ONNXRuntime share an OpenMP thread pool. Loading ONNX Runtime first (phase 7 test) and then LightGBM (phase 9 bundle test) in the same process causes a SIGSEGV. `load_bundle()` enforces the correct order internally (LGB → ONNX), but a prior test can pre-load ONNX and break that invariant. Each file is correct in isolation.

```bash
# Single phase
python -m pytest tests/test_phase10_ml_recommender.py -v

# Skip tests that need the bundle (e.g. CI without artifacts)
python -m pytest tests/ -q -k "not (ARTIFACTS_AVAILABLE)"
```

Tests are marked `skipif(not ARTIFACTS_AVAILABLE)` when they require `artifacts/v1/`.

## Serving bundle

`artifacts/v1/` contains 15 files loaded by `load_bundle()`:

| File | Description |
|------|-------------|
| `faiss.index` | FAISS IndexFlatIP (3883 × 384) |
| `item_ids.npy` | item index → movie_id mapping |
| `embeddings.npy` | L2-normalised content embeddings (3883 × 384) |
| `als_item_factors.npy` | ALS item factors (3883 × 128) |
| `ranker.txt` | LightGBM booster (native text format) |
| `popularity.npy` | Global popularity counts (3883,) |
| `demographic_popularity.json` | Per-cell age×gender popularity scores |
| `item_features.npy` | Per-item features for reranker (3883 × 3) |
| `movies_meta.json` | `{movie_id: {title, genres}}` for evidence building |
| `encoder.onnx` | ONNX text encoder (90 MB, opset 14) |
| `tokenizer.json` | HuggingFace tokenizer config |
| `genre_vocabulary.json` | 18-genre label → index map |
| `feature_list.json` | 15 reranker feature names |
| `blend_config.json` | Serving hyperparameters |
| `config.json` | SHA-256 checksums + training metadata |

**Load order matters:** LightGBM booster must be loaded before ONNXRuntime to avoid an OpenMP thread-pool conflict (SIGSEGV on some platforms). `load_bundle()` enforces this.

**Forbidden imports at serving time:** `torch`, `sentence_transformers`, `mlflow`, `implicit`. Verified by `TestForbiddenImports` in `tests/test_phase9_bundle.py`.

## Backend integration

```python
# backend/app/services/recommender.py — already wired
from matinee_ml.serving.recommender import MLRecommender

rec = MLRecommender("ml/artifacts/v1")
response = rec.recommend(db_session, user, limit=20)
similar  = rec.similar(db_session, movie_id=1, limit=10)
```

Override the bundle path at runtime:

```bash
ML_BUNDLE_DIR=/absolute/path/to/artifacts/v1 uvicorn app.main:app
```

### Not implemented: negative ALS signal via "Not For Me"

The "Not For Me" button logs a `dismiss` interaction and permanently excludes that movie from the user's recommendations. It does not feed back into the ALS model.

ALS implicit feedback supports negative signals in principle — dismissed movies could be added to the fold-in with a very low confidence value (e.g. `C = 1 + alpha * 0.1`) to steer the user vector away from similar items. This is not implemented here; dismissal is treated as exclusion only.

## Configuration

All hyperparameters in `artifacts/v1/blend_config.json`:

```json
{
  "min_seeds_for_foldin": 1,
  "als_alpha": 40.0,
  "als_regularization": 0.01,
  "candidate_k_per_source": 200,
  "reranker_top_k": 50
}
```

Regenerate the bundle with updated values by editing `export_bundle.py:DEFAULT_BLEND_CONFIG` and re-running `export_bundle.py`.

## Dependencies

Training deps (not needed at serving time): `implicit`, `sentence-transformers`, `torch`, `mlflow`, `scikit-learn`, `pandas`.

Serving deps only: `numpy`, `scipy`, `faiss-cpu`, `lightgbm`, `onnxruntime`, `tokenizers`.
