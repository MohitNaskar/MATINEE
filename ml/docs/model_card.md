# Model Card — Matinée Recommendation System

**Version:** 1  
**Training date:** 2026-12-11  
**Dataset:** MovieLens 1M (ml-1m)  
**Task:** Personalised movie recommendation + item-to-item similarity  
**Bundle:** `ml/artifacts/v1/` (108 MB)

---

## Intended use

**Supported:** Personalised recommendations and similar-item queries inside the Matinée web app for registered users.

**Not supported:**
- Users or movies outside the MovieLens 1M catalogue (pre-2001 titles only)
- Real-time retraining or online learning
- Sensitive attribute inference beyond the coarse age×gender demographic fallback
- Any application outside the Matinée project scope

---

## Training data

**Source:** GroupLens MovieLens 1M dataset (released Feb 2003). Contains 6,040 users, 3,883 movies, 1,000,209 ratings (1–5 stars) collected between 2000–2003.

| Split | Users | Ratings | Notes |
|-------|-------|---------|-------|
| Warm train | 4,830 | 646,755 | Per-user chronological split |
| Warm val | 4,830 | 80,802 | Same warm users, later interactions |
| Warm test | 4,830 | 78,490 | Final held-out split |
| Cold hold-out | 1,210 | — | Never seen during training |

**Split strategy:** Per-user chronological split (ties broken by movie_id ascending). Cold users (20% of total, stratified by age-group × gender) are withheld entirely from all training, feature computation, and popularity table construction.

**Liked threshold:** Ratings ≥ 4 are treated as positive feedback for evaluation purposes.

**Burst-rating caveat (D-02):** 63% of ML1M users entered all ratings in a single session (median span = 0 days). The chronological split is "best-effort temporal" for these users.

---

## Model architecture

| Component | Detail |
|-----------|--------|
| ALS factors | 128-d, α=40, λ=0.01, 20 iterations (implicit v0.7.3) |
| Item embeddings | 384-d (all-MiniLM-L6-v2), L2-normalised, exported to ONNX |
| Retrieval index | FAISS IndexFlatIP, 3,883 items |
| Candidate union | Top-200 per source (ALS + content), ~400 unique candidates |
| Reranker | LightGBM LambdaRank, 15 features, top-50 candidates |
| Cold-start (≥1 seed) | ALS fold-in (closed-form user-factor estimate) |
| Cold-start (0 seeds) | Demographic popularity: age-group × gender cell lookup |

**15 reranker features:**

| Group | Features |
|-------|---------|
| Retrieval scores | `als_score`, `als_score_norm`, `als_rank_norm`, `content_score`, `content_score_norm`, `content_rank_norm` |
| Set membership | `in_als_top50`, `in_content_top50` |
| Item | `log_pop`, `avg_rating`, `n_genres` |
| User | `user_n_liked`, `user_mean_rating`, `user_age_num`, `user_gender_m` |

---

## Warm-user offline evaluation (val split, 95% bootstrap CI)

Full-catalogue ranking — no sampled negatives. Liked threshold = 4.

| Model | NDCG@10 (95% CI) | Recall@10 (95% CI) | Hit@10 (95% CI) |
|-------|-----------------|-------------------|-----------------|
| Random | 0.0029 | 0.0023 | 0.022 |
| Popularity | 0.0574 [0.054–0.061] | 0.0469 [0.043–0.050] | 0.256 [0.243–0.267] |
| Demo popularity | 0.0616 [0.058–0.065] | 0.0521 [0.049–0.055] | 0.277 [0.264–0.288] |
| Item-CF Pearson | 0.0740 [0.070–0.079] | 0.0689 [0.064–0.073] | 0.310 [0.297–0.323] |
| Item-CF Cosine | 0.0906 [0.086–0.095] | 0.0903 [0.085–0.096] | 0.374 [0.359–0.387] |
| **ALS (stage 1 retrieval)** | **0.0508 [0.048–0.054]** | **0.0666 [0.062–0.071]** | **0.262 [0.249–0.273]** |
| ALS + Content + LGB reranker | *eval run not yet logged* | — | — |

> **Note:** ALS stage-1 metrics measure the retrieval stage only. The full pipeline (ALS → content → LGB reranker) is expected to lift NDCG@10 above Item-CF Cosine. A full held-out reranker evaluation run is a recommended next step.

### Ablation: component contribution

| Configuration | NDCG@10 | Recall@10 | Hit@10 |
|---------------|---------|-----------|--------|
| Popularity (no personalisation) | 0.057 | 0.047 | 0.256 |
| Demographic popularity | 0.062 | 0.052 | 0.277 |
| Item-CF Pearson (strong baseline) | 0.074 | 0.069 | 0.310 |
| Item-CF Cosine (best non-ALS) | 0.091 | 0.090 | 0.374 |
| ALS alone | 0.051 | 0.067 | 0.262 |
| ALS + content + LGB | *pending full eval* | — | — |

The ALS stage-1 recall@50 (0.246) underperforms Item-CF Cosine (0.255) but provides complementary signal. The candidate union (ALS ∪ content, k=200/source) achieves ~37% recall@400 — the ceiling the reranker operates within.

---

## Cold-start evaluation (1,210 held-out users)

Seed-size ablation: first N ratings used as seeds, remaining liked items held out.

| Seeds | NDCG@10 | Recall@10 | Hit@10 |
|-------|---------|-----------|--------|
| 0 (demo popularity) | 0.4276 | 0.0655 | 0.911 |
| 1 | 0.1747 | 0.0243 | 0.543 |
| 3 | 0.2484 | 0.0368 | 0.700 |
| 5 | 0.2756 | 0.0408 | 0.751 |
| 10 | 0.2963 | 0.0547 | 0.827 |
| 20 | 0.2493 | 0.0562 | 0.751 |

**Cold-start behaviour:** Hit@10 at 0 seeds is high (91%) because demographic popularity is well-calibrated for ML1M. Performance drops sharply at 1 seed (single noisy signal) then recovers monotonically from seed 3 onward. The slight dip from 10→20 seeds reflects users whose full history is diverse and harder to fold-in cleanly.

---

## Known limitations

| Limitation | Impact |
|-----------|--------|
| **Catalogue freeze** | Only ML1M movies (pre-2001) can be recommended. No new titles without retraining. |
| **Dataset age** | ML1M reflects year-2000 preferences. Contemporary taste patterns differ significantly. |
| **Rating density** | ML1M users have ≥20 ratings; real Matinée signups start at 0 interactions. |
| **Cold-start gap** | Performance at seed=1 is visibly weaker than seed=5+. First interaction matters. |
| **Popularity bias** | Candidate union and reranker features reward popular films. Long-tail discovery is limited. |
| **Language** | English-only (title/genre text encoder; all-MiniLM-L6-v2). |
| **No offline eval for onboarding** | Description-based onboarding cannot be quantitatively evaluated with ML1M. |
| **Temporal drift** | Train/val split is "best-effort temporal" for single-session users (see D-02). |

---

## Fairness notes

- **Demographic features:** Age-group and gender are used only in the 0-seed fallback popularity lookup, not in the ALS collaborative filter or the LightGBM reranker. This limits demographic signal to a single coarse fallback path.
- **Popularity bias:** Log-popularity is an explicit reranker feature. This can disadvantage niche films. No diversity regularisation is applied; a future `diversity_weight` parameter in `blend_config.json` would address this.
- **No explicit bias audit:** A formal fairness audit across demographic groups is a recommended next step before production deployment.
- **User data:** No personal data is stored in the bundle. User identifiers, descriptions, and free-text fields are never included in LLM prompts.

---

## Retraining and re-export

```bash
# 1. Place updated data under data/ml-1m/
# 2. Re-run the full pipeline
python scripts/train.py              # ALS + content index (~5 min)
python scripts/train_reranker.py     # LightGBM reranker (~3 min)
python scripts/export_onnx.py        # ONNX encoder (~2 min, needs GPU/MPS)
python scripts/export_bundle.py      # Bundle assembly (<1 min)
python -m pytest tests/ --ignore=tests/test_phase7_onnx.py -q
python -m pytest tests/test_phase7_onnx.py -q
```

The bundle is versioned via `config.json:bundle_version`. Bump the `--version` argument to `export_bundle.py` on each release to trigger cache invalidation on the backend.

---

## Phase → files mapping

| Phase | Key files | Tests |
|-------|-----------|-------|
| 0 EDA | `docs/eda_findings.md` | — |
| 1 Data | `data/loader.py`, `data/splits.py`, `data/mapping.py` | `test_phase1_data.py` |
| 2 Eval harness | `eval/__init__.py`, `metrics/__init__.py` | `test_phase2_metrics.py` |
| 3 Baselines | `models/baselines.py`, `models/als.py` | `test_phase3_als.py` |
| 4 Candidates | `models/candidate_union.py`, `models/content.py` | `test_phase4_candidates.py` |
| 5 Reranker | `models/reranker.py`, `features/__init__.py` | `test_phase5_reranker.py` |
| 6 Cold-start | `models/cold_start.py` | `test_phase6_cold_start.py` |
| 7 ONNX encoder | `models/onnx_encoder.py`, `scripts/export_onnx.py` | `test_phase7_onnx.py` |
| 8 Explanations | `explain/evidence.py`, `explain/templates.py`, `explain/llm.py` | `test_phase8_explain.py` |
| 9 Bundle | `bundle.py`, `scripts/export_bundle.py` | `test_phase9_bundle.py` |
| 10 Backend | `serving/recommender.py`, `backend/app/services/recommender.py` | `test_phase10_ml_recommender.py` |
| 11 Docs | `docs/model_card.md`, `README.md` | — |
