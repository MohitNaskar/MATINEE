"""ML-backed recommender: ALS fold-in + content + LightGBM reranker.

Implements the backend Recommender Protocol (app.services.recommender).
Bundle is loaded lazily on first request.

Serving-safe imports only: numpy, scipy, faiss, lightgbm, onnxruntime, tokenizers.
No: torch, sentence_transformers, mlflow, implicit.

Backend ↔ ML format translations:
  age_group : "25_34"  → "25-34"   (underscores → hyphens; "50_plus" → "50-55")
  gender    : "male"   → "M",  "female" → "F"
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Format translation tables
# ---------------------------------------------------------------------------

_AGE_GROUP_MAP: dict[str, str] = {
    "under_18": "under_18",
    "18_24": "18-24",
    "25_34": "25-34",
    "35_44": "35-44",
    "45_49": "45-49",
    "50_plus": "50-55",
}

_AGE_BUCKET_ORDER: dict[str, int] = {
    "under_18": 0, "18-24": 1, "25-34": 2, "35-44": 3,
    "45-49": 4, "50-55": 5, "56+": 6,
}

_DEFAULT_K_PER_SOURCE = 200
_DEFAULT_RERANKER_K = 50


# ---------------------------------------------------------------------------
# Poster URL helper (lazy backend import)
# ---------------------------------------------------------------------------

def _build_poster_url(poster_path: Optional[str]) -> Optional[str]:
    if not poster_path:
        return None
    try:
        from app import config as _cfg
        base = _cfg.TMDB_IMAGE_BASE.rstrip("/")
        return f"{base}/{_cfg.POSTER_SIZE}{poster_path}"
    except (ImportError, AttributeError):
        return None


# ---------------------------------------------------------------------------
# MLRecommender
# ---------------------------------------------------------------------------

class MLRecommender:
    """Recommender backed by the trained ML bundle.

    Parameters
    ----------
    bundle_dir       : path to artifacts/v1 directory
    verify_checksums : passed through to load_bundle (default True)
    """

    def __init__(self, bundle_dir: str | Path, verify_checksums: bool = True) -> None:
        self._bundle_dir = Path(bundle_dir)
        self._verify = verify_checksums
        self._bundle = None
        self._YTY: Optional[np.ndarray] = None

    # ------------------------------------------------------------------
    # Recommender Protocol
    # ------------------------------------------------------------------

    def recommend(self, db, user, limit: int = 20):
        """Return personalised recommendations for user."""
        try:
            return self._recommend_impl(db, user, limit)
        except Exception as exc:
            logger.exception("MLRecommender.recommend failed: %s", exc)
            from app.schemas.recommendation import RecommendationMovie, RecommendationsResponse
            stub = RecommendationMovie(id=0, title="No recommendations yet", score=0.0, reason="")
            return RecommendationsResponse(top_pick=stub, ranked=[], sections=[])

    def similar(self, db, movie_id: int, user=None, limit: int = 10):
        """Return movies similar to movie_id."""
        try:
            return self._similar_impl(db, movie_id, limit)
        except Exception as exc:
            logger.exception("MLRecommender.similar failed: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Bundle (lazy load)
    # ------------------------------------------------------------------

    def _load_bundle(self):
        if self._bundle is None:
            from matinee_ml.bundle import load_bundle
            self._bundle = load_bundle(self._bundle_dir, self._verify)
            IF = self._bundle.als_item_factors.astype(np.float64)
            self._YTY = (IF.T @ IF).astype(np.float64)
            logger.info("MLRecommender bundle loaded from %s", self._bundle_dir)
        return self._bundle

    # ------------------------------------------------------------------
    # recommend() pipeline
    # ------------------------------------------------------------------

    def _recommend_impl(self, db, user, limit: int):
        from app.models import Rating, Watchlist, Interaction
        from app.schemas.recommendation import (
            RecommendationMovie,
            RecommendationSection,
            RecommendationsResponse,
        )
        from sqlalchemy import select

        b = self._load_bundle()

        # --- 1. Seed ratings from DB ---
        ratings = db.scalars(select(Rating).where(Rating.user_id == user.id)).all()
        seed_rows: list[tuple[int, float]] = [(r.movie_id, float(r.value)) for r in ratings]
        seen_ids: set[int] = {r.movie_id for r in ratings}

        wl_ids: set[int] = {
            w.movie_id for w in
            db.scalars(select(Watchlist).where(Watchlist.user_id == user.id)).all()
        }

        dismissed_ids: set[int] = {
            i.movie_id for i in
            db.scalars(
                select(Interaction).where(
                    Interaction.user_id == user.id,
                    Interaction.type == "dismiss",
                )
            ).all()
        }

        # Favourites treated as high-confidence seeds
        try:
            from app.models import ProfileFavourite
            favs = db.scalars(
                select(ProfileFavourite).where(ProfileFavourite.user_id == user.id)
            ).all()
            for f in favs:
                if f.movie_id not in seen_ids:
                    seed_rows.append((f.movie_id, 5.0))
                    seen_ids.add(f.movie_id)
        except Exception:
            pass

        exclude_movie_ids = seen_ids | wl_ids | dismissed_ids

        # --- 2. User profile ---
        try:
            from app.models import Profile
            profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
            raw_age = (profile.age_group if profile and profile.age_group else "25_34")
            raw_gender = (profile.gender if profile and profile.gender else "male")
        except Exception:
            raw_age, raw_gender = "25_34", "male"

        ml_age = _AGE_GROUP_MAP.get(raw_age, "25-34")
        ml_gender = "M" if raw_gender == "male" else "F"

        # --- 3. Map seeds to item indices ---
        seed_indices: list[int] = []
        seed_values: list[float] = []
        liked_seed_indices: list[int] = []  # rating >= 4 only, used for explanation anchors
        for mid, rating in seed_rows:
            m_idx = b.mapping.movie_id2idx.get(int(mid))
            if m_idx is not None:
                seed_indices.append(int(m_idx))
                seed_values.append(float(rating))
                if rating >= 4.0:
                    liked_seed_indices.append(int(m_idx))

        exclude_item_indices: set[int] = set()
        for mid in exclude_movie_ids:
            m_idx = b.mapping.movie_id2idx.get(int(mid))
            if m_idx is not None:
                exclude_item_indices.add(int(m_idx))

        exc_arr = np.array(list(exclude_item_indices), dtype=np.int32)

        # --- 4. ALS scores (fold-in or demographic fallback) ---
        from matinee_ml.models.cold_start import als_fold_in

        min_seeds = int(b.blend_config.get("min_seeds_for_foldin", 1))
        if len(seed_indices) >= min_seeds:
            u = als_fold_in(
                b.als_item_factors,
                np.array(seed_indices, dtype=np.int32),
                np.array(seed_values, dtype=np.float32),
                YTY=self._YTY,
                alpha=float(b.blend_config.get("als_alpha", 40.0)),
                regularization=float(b.blend_config.get("als_regularization", 0.01)),
            )
            als_scores = (b.als_item_factors @ u).astype(np.float64)
        else:
            cell = (ml_age, ml_gender)
            als_scores = b.demo_popularity.get(
                cell, b.global_popularity
            ).astype(np.float64)

        # --- 5. Content scores (mean-pooled seed embeddings) ---
        if seed_indices:
            seed_embs = b.embeddings[np.array(seed_indices, dtype=np.int32)]
            query_emb = seed_embs.mean(axis=0)
            norm = float(np.linalg.norm(query_emb))
            if norm > 1e-9:
                query_emb = query_emb / norm
            content_scores = (b.embeddings @ query_emb).astype(np.float64)
        else:
            content_scores = b.global_popularity.astype(np.float64)

        # --- 6. Candidate union: top-K per source ---
        from matinee_ml.eval import rank_items

        k = int(b.blend_config.get("candidate_k_per_source", _DEFAULT_K_PER_SOURCE))
        reranker_k = int(b.blend_config.get("reranker_top_k", _DEFAULT_RERANKER_K))

        als_top = rank_items(als_scores, exc_arr, k)
        con_top = rank_items(content_scores, exc_arr, k)
        als_top50_set = set(als_top[:50].tolist())
        con_top50_set = set(con_top[:50].tolist())

        seen_set: set[int] = set()
        candidates: list[int] = []
        for idx in np.concatenate([als_top, con_top]):
            iidx = int(idx)
            if iidx not in seen_set:
                seen_set.add(iidx)
                candidates.append(iidx)

        candidates = candidates[:reranker_k]
        if not candidates:
            return self._popularity_fallback(db, exclude_movie_ids, limit)

        cand_arr = np.array(candidates, dtype=np.int32)

        # --- 7. Build feature matrix ---
        from matinee_ml.features import ItemFeatures, UserFeatures, build_candidate_feature_matrix

        cand_als = als_scores[cand_arr].astype(np.float32)
        cand_con = content_scores[cand_arr].astype(np.float32)

        n_liked = float(sum(1 for _, r in seed_rows if r >= 4.0))
        mean_rat = float(np.mean([r for _, r in seed_rows])) if seed_rows else 2.5
        age_num = float(_AGE_BUCKET_ORDER.get(ml_age, 2))
        gender_m = 1.0 if ml_gender == "M" else 0.0

        item_feats = ItemFeatures(
            log_pop=b.item_features[:, 0],
            avg_rating=b.item_features[:, 1],
            n_genres=b.item_features[:, 2],
        )
        user_feats = UserFeatures(
            n_liked=np.array([n_liked], dtype=np.float32),
            mean_rating=np.array([mean_rat], dtype=np.float32),
            age_num=np.array([age_num], dtype=np.float32),
            gender_m=np.array([gender_m], dtype=np.float32),
        )

        X = build_candidate_feature_matrix(
            item_indices=cand_arr,
            als_scores=cand_als,
            content_scores=cand_con,
            als_top50_set=als_top50_set,
            content_top50_set=con_top50_set,
            item_feats=item_feats,
            user_feats=user_feats,
            user_idx=0,
        )

        # --- 8. LGB reranker ---
        reranker_scores = b.lgbm_booster.predict(X).astype(np.float64)
        reranker_order = np.argsort(reranker_scores)[::-1]

        # Percentiles over the full candidate pool (higher = better)
        from matinee_ml.explain import scores_to_percentiles
        all_percentiles = scores_to_percentiles(reranker_scores.astype(np.float32))

        # --- 9. Build movies_df for evidence (candidates + seeds) ---
        import pandas as pd
        all_meta_indices = set(cand_arr.tolist()) | set(seed_indices)
        meta_rows: list[dict] = []
        for m_idx in all_meta_indices:
            mid = b.mapping.idx2movie_id.get(int(m_idx))
            if mid is None:
                continue
            meta = b.movies_meta.get(str(mid), {"title": f"Movie {mid}", "genres": []})
            meta_rows.append(
                {"movie_id": int(mid), "title": meta["title"], "genres": meta["genres"]}
            )
        movies_df = (
            pd.DataFrame(meta_rows)
            if meta_rows
            else pd.DataFrame(columns=["movie_id", "title", "genres"])
        )

        # --- 10. Fetch DB Movie objects for top results ---
        from app.models import Movie as DBMovie
        top_indices = cand_arr[reranker_order[:limit + 2]]
        top_movie_ids = [int(b.mapping.idx2movie_id[int(i)]) for i in top_indices]
        db_movies = db.scalars(
            select(DBMovie).where(DBMovie.id.in_(top_movie_ids))
        ).all()
        movie_map = {m.id: m for m in db_movies}

        # --- 11. Assemble RecommendationMovie list ---
        from matinee_ml.explain import build_evidence, generate_reason

        recs: list[RecommendationMovie] = []
        for pos, cand_pos in enumerate(reranker_order):
            if len(recs) >= limit:
                break
            m_idx = int(cand_arr[cand_pos])
            mid = int(b.mapping.idx2movie_id.get(m_idx, -1))
            if mid < 0:
                continue
            db_movie = movie_map.get(mid)
            if db_movie is None:
                continue

            percentile = int(all_percentiles[cand_pos])
            norm_score = round(percentile / 100.0, 4)

            ev = build_evidence(
                rec_item_idx=m_idx,
                als_score=float(als_scores[m_idx]),
                content_score=float(content_scores[m_idx]),
                score_percentile=percentile,
                movies_df=movies_df,
                mapping=b.mapping,
                seed_item_indices=liked_seed_indices if liked_seed_indices else None,
                embeddings=b.embeddings if seed_indices else None,
            )
            reason = generate_reason(ev)

            recs.append(RecommendationMovie(
                id=mid,
                title=db_movie.title,
                year=db_movie.year,
                genres=list(db_movie.genres or []),
                poster_url=_build_poster_url(db_movie.poster_path),
                score=norm_score,
                reason=reason,
            ))

        if not recs:
            return self._popularity_fallback(db, exclude_movie_ids, limit)

        sections = [
            RecommendationSection(
                title="Recommended for you",
                reason_source="ml_model",
                movies=recs[:min(6, len(recs))],
            )
        ]
        return RecommendationsResponse(top_pick=recs[0], ranked=recs[1:], sections=sections)

    # ------------------------------------------------------------------
    # similar() pipeline
    # ------------------------------------------------------------------

    def _similar_impl(self, db, movie_id: int, limit: int):
        from app.models import Movie as DBMovie
        from app.schemas.recommendation import RecommendationMovie
        from sqlalchemy import select

        b = self._load_bundle()

        m_idx = b.mapping.movie_id2idx.get(int(movie_id))
        if m_idx is None:
            return []

        query_emb = b.embeddings[m_idx : m_idx + 1].astype(np.float32)

        _, raw_indices = b.content_index._index.search(query_emb, limit + 1)
        sim_indices = [int(i) for i in raw_indices[0] if i >= 0 and i != m_idx][:limit]

        if not sim_indices:
            return []

        sim_movie_ids = [int(b.mapping.idx2movie_id[i]) for i in sim_indices]
        db_movies = db.scalars(
            select(DBMovie).where(DBMovie.id.in_(sim_movie_ids))
        ).all()
        movie_map = {m.id: m for m in db_movies}

        result: list[RecommendationMovie] = []
        n = max(len(sim_movie_ids), 1)
        for rank, mid in enumerate(sim_movie_ids):
            m = movie_map.get(mid)
            if m is None:
                continue
            score = round(1.0 - rank / n, 4)
            result.append(RecommendationMovie(
                id=mid,
                title=m.title,
                year=m.year,
                genres=list(m.genres or []),
                poster_url=_build_poster_url(m.poster_path),
                score=score,
                reason="Similar content",
            ))

        return result

    # ------------------------------------------------------------------
    # Popularity fallback
    # ------------------------------------------------------------------

    def _popularity_fallback(self, db, exclude_movie_ids: set[int], limit: int):
        from app.models import Movie as DBMovie
        from app.schemas.recommendation import (
            RecommendationMovie,
            RecommendationSection,
            RecommendationsResponse,
        )
        from sqlalchemy import select

        b = self._load_bundle()

        pop_order = np.argsort(b.global_popularity)[::-1]
        result_ids: list[int] = []
        for m_idx in pop_order:
            mid = int(b.mapping.idx2movie_id.get(int(m_idx), -1))
            if mid < 0 or mid in exclude_movie_ids:
                continue
            result_ids.append(mid)
            if len(result_ids) >= limit:
                break

        if not result_ids:
            stub = RecommendationMovie(id=0, title="No recommendations yet", score=0.0, reason="")
            return RecommendationsResponse(top_pick=stub, ranked=[], sections=[])

        db_movies = db.scalars(
            select(DBMovie).where(DBMovie.id.in_(result_ids))
        ).all()
        movie_map = {m.id: m for m in db_movies}

        recs: list[RecommendationMovie] = []
        n = max(len(result_ids), 1)
        for rank, mid in enumerate(result_ids):
            m = movie_map.get(mid)
            if m is None:
                continue
            recs.append(RecommendationMovie(
                id=mid,
                title=m.title,
                year=m.year,
                genres=list(m.genres or []),
                poster_url=_build_poster_url(m.poster_path),
                score=round(1.0 - rank / n, 4),
                reason="Popular right now",
            ))

        if not recs:
            stub = RecommendationMovie(id=0, title="No recommendations yet", score=0.0, reason="")
            return RecommendationsResponse(top_pick=stub, ranked=[], sections=[])

        sections = [RecommendationSection(
            title="Popular picks", reason_source="popularity", movies=recs[:6],
        )]
        return RecommendationsResponse(top_pick=recs[0], ranked=recs[1:], sections=sections)
