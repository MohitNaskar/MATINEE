# Architecture Decisions — Matinée ML

> Format: **D-NN**: Decision title  
> Status: accepted | superseded | under review  
> Each entry records the problem, the choice made, the alternatives considered, and the reason.

---

## D-01: Reuse `backend/data.py` as the source of truth for `load_ml1m`

**Status:** accepted

**Problem:** The backend already has `load_ml1m()` and `temporal_split()` in `backend/data.py`. Duplicating the logic would create divergence.

**Decision:** Copy the content into `matinee_ml/data/loader.py` and keep both files byte-for-byte equivalent except for the `DATA_DIR` default (which the ML package resolves from an environment variable or config). Both files are owned by this project; a CI check will diff them and alert on divergence. See `tests/test_data.py::test_loader_matches_backend_loader` (which imports both and checks they produce identical DataFrames on a fixed seed of rows).

**Alternative considered:** Import `backend.data` directly — rejected because `matinee_ml` must be installable independently and the backend is not a declared dependency.

---

## D-02: Burst-rating caveat in temporal split

**Status:** accepted

**Problem:** 63% of ML-1M users entered all their ratings in a single session (median span = 0 days; >4,000 users have > 50 ratings on one day). A strict timestamp-only split assigns all such users' ratings to either train or test/val, depending on exact second.

**Decision:** Perform per-user chronological split by timestamp, with ties broken deterministically by `movie_id` ascending. The resulting split is "best-effort temporal". Document the limitation explicitly:
- It matters for OFFLINE evaluation (the temporal ordering is partly fictitious).
- It does NOT matter for SERVING (real app users rate films over days or weeks).

The split test suite asserts that for every warm user, all val/test timestamps ≥ the user's max train timestamp (this condition is trivially satisfied for single-session users because there is no overlap, not because the ordering is meaningful).

---

## D-03: 20% cold-hold-out stratified by age_group × gender

**Status:** accepted

**Problem:** We need a realistic simulation of brand-new users who have no interaction history.

**Decision:** Hold out 20% of ML-1M users entirely (stratified by `age_group × gender`). Their ratings are never seen during training, feature computation, popularity table construction, or hyperparameter tuning. They are used only in Phase 6 cold-start evaluation.

**Alternative considered:** Random hold-out — rejected because it would leave some demographic cells severely underrepresented in the cold eval set.

---

## D-04: Liked threshold = 4

**Status:** accepted

**See:** `docs/eda_findings.md#liked-threshold`

**Decision:** `rating >= 4` is the binary "liked" signal for NDCG relevance, Recall, and CF feedback. Rating >= 5 is used as the boosted-gain label (gain=2 vs gain=1 for rating=4) in graded NDCG.

---

## D-05: ONNX encoder for serving (no torch in backend)

**Status:** accepted (Phase 7 target)

**Problem:** `sentence-transformers` requires PyTorch, which is too heavy for the serving path. The backend must run on a small instance.

**Decision:** Export the `all-MiniLM-L6-v2` encoder to ONNX using `optimum`. Implement tokenisation, mean-pooling and L2-normalisation in `matinee_ml/inference` using only `onnxruntime`, `tokenizers`, and `numpy`. Parity test: cosine similarity ≥ 0.99 against original encoder over 200 texts.

**Fallback:** If ONNX export proves impractical, use a hosted embedding API and document this in the model card. Never silently add `torch` to the backend.

---

## D-06: Backend serving imports only light dependencies

**Status:** accepted

**Allowed in `matinee_ml/inference`:** `numpy`, `scipy`, `faiss`, `lightgbm`, `onnxruntime`, `tokenizers`.

**Blocked:** `torch`, `sentence-transformers`, `mlflow`, `implicit`.

A test (`tests/test_blocked_imports.py`) imports `matinee_ml.inference` in a patched environment where the blocked packages raise `ImportError` and asserts none are imported.

---

## D-07: Score normalisation (0–1 internally, 0–100 in API)

**Status:** accepted

**Problem:** The backend `Recommender` Protocol specifies `score: 0.0–1.0`; the front-end renders as 0–100.

**Decision:** The reranker produces a raw LightGBM score. We convert to 0–1 by percentile rank within the user's candidate list (rank / N, rescaled). This is monotonic and interpretable as "relative match position." The model card and API docs describe it as a "ranking-based match score, not a probability."

---

## D-08: LLM explanation layer is opt-in

**Status:** accepted

**Decision:** Template reasons are always generated from structured evidence (anchor film, shared genres, similarity value). LLM rewriting is behind `USE_LLM_REASONS=1` env var and a model-name env var. The LLM receives only film titles, genres, and the anchor film — never user identifiers. On timeout (3 s), error, or validation failure, fall back to template silently.

---

## D-09: Final bundle refit on train + validation

**Status:** accepted

**Decision:** After Phase 5 test evaluation (gated), retrain on warm-train + warm-val with the chosen hyperparameters for the exported bundle. `config.json` explicitly states that the reported test metrics come from the train-only run. The cold-start models (fold-in, demographic tables) are always fit on warm-train only (cold users are never touched).

---

## D-10: Minimum film count = 5 for features

**Status:** accepted

**Problem:** 663 films have < 20 ratings; 1 film has only 1 rating.

**Decision:** Use `min_ratings_per_movie = 5` as the threshold for including a film in popularity feature tables. Films below the threshold still appear in the FAISS index (content-only signal) and in the catalogue, but their popularity score is 0. The CF model naturally de-weights low-count items via regularisation.

---

## D-11: Sampled negatives are not used in evaluation

**Status:** accepted

**Decision:** Full-catalogue ranking (exclude only the user's training items) is used for all offline metrics. Sampled-negative evaluation biases NDCG and Recall upward (easy negatives inflate scores). This is slower but correct.

---

## D-12: MLflow logs to local `./mlruns`

**Status:** accepted

**Decision:** `mlflow.set_tracking_uri("./mlruns")` relative to the `ml/` directory. Add `mlruns/` to `.gitignore`. Every run logs: params from config YAML, metrics, data hash (SHA-256 of the first 10,000 bytes of `ratings.dat`), git commit, config file path, and a per-user metrics parquet as an artifact.
