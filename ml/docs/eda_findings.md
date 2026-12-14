# EDA Findings — Matinée ML

> Generated from MovieLens 1M dataset. Notebook: `notebooks/understanding.ipynb`.
> Missing analyses (ratings, long-tail, timestamps) run via Python against `backend/data/ml-1m/`.

---

## Dataset Counts and Sparsity

| Metric | Value |
|--------|-------|
| Users | 6,040 |
| Movies | 3,883 |
| Ratings | 1,000,209 |
| Matrix sparsity | 95.74% |

**Decision driven:** Sparsity is high enough that CF needs regularisation; item-side cold start is minimal (all 3,883 films have at least 1 rating), but 663 films have fewer than 20 ratings. We set `min_ratings_per_movie = 5` for feature computation (popularity table) while keeping all films in the catalogue.

---

## Rating Distribution

| Rating | Count | % |
|--------|-------|---|
| 1 | 56,174 | 5.6% |
| 2 | 107,557 | 10.8% |
| 3 | 261,197 | 26.1% |
| 4 | 348,971 | 34.9% |
| 5 | 226,310 | 22.6% |

- Mean rating: **3.58** · Median: **4.0**
- Distribution is left-skewed (ratings cluster at 4; few 1-star ratings).

### Liked Threshold Decision

| Threshold | "Liked" count | Coverage |
|-----------|---------------|----------|
| ≥ 3 | 836,478 | 83.6% |
| ≥ 4 | 575,281 | 57.5% |
| ≥ 5 | 226,310 | 22.6% |

**Decision → `LIKED_THRESHOLD = 4`** (default). Rating ≥ 4 gives a clear positive signal (57.5% of events) without being too sparse. Rating ≥ 3 is too permissive given the leftward skew. NDCG will also use graded gains (1 for rating=4, 2 for rating=5) as a secondary metric.

---

## Ratings per User

| Statistic | Value |
|-----------|-------|
| Min | 20 (ML-1M guarantees this) |
| Median | 96 |
| Mean | 165.6 |
| Max | 2,314 |

**Decision:** No user filtering needed (ML-1M already enforces min 20). The warm/cold split test must assert this remains true after warm-train split.

---

## Ratings per Film (Long-Tail)

| Statistic | Value |
|-----------|-------|
| Min | 1 |
| Median | 124 |
| Mean | 269.9 |
| Max | 3,428 |
| Films with < 20 ratings | 663 (17.1%) |

**Popularity concentration:**
- Top 10% of films (370) attract **44.4%** of all ratings
- Top 20% of films (741) attract **65.2%** of all ratings
- Bottom 50% of films (1,853) attract only **7.6%** of ratings

**Decision:** Strong long-tail confirms the need for a popularity-bias counter. Catalogue coverage@k will be tracked as a primary diversity metric. Minimum film count filter set to 5 for features (keeps 3,883 films for candidate retrieval but excludes very rare films from popularity features).

---

## Timestamp Analysis

| Metric | Value |
|--------|-------|
| Earliest rating | 2000-04-25 |
| Latest rating | 2003-02-28 |
| Median user activity span | **0 days** |
| Users with span < 1 day | 3,801 (62.9%) |
| Users with span < 7 days | 4,243 (70.2%) |
| Max ratings in one day by one user | 1,442 |
| Users with > 50 ratings in one day | 4,011 (66.4%) |

> **Burst-rating caveat:** The majority of ML-1M users entered all their ratings in a single session, not over time. This means per-user chronological splitting by timestamp is unreliable for 63% of users — ties must be broken deterministically (by `movie_id`). The temporal split should be documented as "approximate chronological" for ML-1M. This does NOT affect production serving (real app users accumulate ratings gradually over time).

**Decision:** Keep temporal split (closest thing to chronological order), break ties by `movie_id` ascending. Record the burst caveat in `docs/decisions.md` and in comments on the split function.

---

## User Demographics

### Gender

| Gender | Count | % |
|--------|-------|---|
| Male | 4,331 | 71.7% |
| Female | 1,709 | 28.3% |

Male-skewed ~72/28. Demographic popularity features will be computed per `(age_group, gender)` cell; small cells fall back to global popularity.

### Age Groups

| Age Group | Count | % |
|-----------|-------|---|
| Under 18 | 222 | 3.7% |
| 18-24 | 1,103 | 18.3% |
| 25-34 | 2,096 | 34.7% |
| 35-44 | 1,193 | 19.8% |
| 45-49 | 550 | 9.1% |
| 50-55 | 496 | 8.2% |
| 56+ | 380 | 6.3% |

- Concentrated in 25-34 (35% of users).
- 222 users have raw age=1 — these are "Under 18 / K-12 students" per the ML-1M README (not data errors).

### Occupation

Top occupations: college/grad student (759), other (711), executive/managerial (679), academic/educator (528), technician/engineer (502). Farmers: 17 (smallest group).

### Cold-Start Split Stratification

The 20% cold-hold-out must be stratified by `age_group × gender` to ensure all demographic cells are represented in evaluation.

---

## Genre Analysis

### Catalogue Distribution (number of films per genre)

Drama (1,603), Comedy (1,200), Action (503), Thriller (492), Romance (471), Horror (343), Adventure (283), Sci-Fi (276), Children's (251), Crime (211), War (143), Documentary (127), Musical (114), Mystery (106), Animation (105), Fantasy (68), Western (68), Film-Noir (44).

### Top Liked Genres by Gender

| Gender | 1st | 2nd | 3rd |
|--------|-----|-----|-----|
| Male | Drama | Comedy | Action |
| Female | Drama | Comedy | Romance |

Male users favour Action/Sci-Fi; female users favour Romance/Thriller over Sci-Fi.

### Top Liked Genres by Age Group

All age groups: Drama > Comedy > Action (by liked-rating volume). Relative preference for Romance and Sci-Fi varies but the top-3 order is consistent, reflecting dataset bias toward these genres.

---

## Year Distribution

Films span 1919–2000. The dataset is a snapshot ending in 2000 (collection year). ~59% of films are from the 1990s (2,283 films). Recency (year) will be a feature.

---

## Plot / TMDB Coverage

| Metric | Value |
|--------|-------|
| Movies in DB | 3,883 |
| With plot text | **0 (0%)** |
| With poster path | 18 (0.5%) |

**Decision:** TMDB enrichment (`seed_movies.py`) has not been run with plot text. All text-dependent steps must degrade gracefully by using `title + genres` only when plot is absent. The `export_movies.py` script will capture this coverage and log it. Phase 4b content embeddings will use `"{title} ({year}). Genres: {genres}."` as the fallback text template.

---

## Summary of Key Config Decisions

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| `LIKED_THRESHOLD` | 4 | Clear positive signal; 57.5% coverage |
| `TOP_K` | 10, 50, 100 | Standard ranking eval points |
| `seed` | 42 | Reproducibility |
| `min_ratings_per_movie` | 5 | Keeps near-all films while filtering extreme outliers |
| `cold_frac` | 0.20 | 20% held-out cold users for cold-path evaluation |
| `val_frac` | 0.10 | 10% warm validation |
| `test_frac` | 0.10 | 10% warm test (guarded behind `--final`) |
