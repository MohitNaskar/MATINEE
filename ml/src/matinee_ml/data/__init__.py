"""matinee_ml.data — data loading, ID mapping, splits, and text building."""
from .loader import load_ml1m, download_ml1m, AGE_BUCKETS, OCCUPATIONS
from .mapping import IdMapping, build_id_mapping, ratings_to_indices
from .splits import temporal_split, cold_split, build_csr, build_liked_csr
from .stats import (
    build_popularity_table,
    build_demographic_popularity,
    save_popularity,
    load_popularity,
    save_demographic_popularity,
    load_demographic_popularity,
    log_popularity_score,
)
from .text import build_film_text

__all__ = [
    "load_ml1m",
    "download_ml1m",
    "AGE_BUCKETS",
    "OCCUPATIONS",
    "IdMapping",
    "build_id_mapping",
    "ratings_to_indices",
    "temporal_split",
    "cold_split",
    "build_csr",
    "build_liked_csr",
    "build_popularity_table",
    "build_demographic_popularity",
    "save_popularity",
    "load_popularity",
    "save_demographic_popularity",
    "load_demographic_popularity",
    "log_popularity_score",
    "build_film_text",
]

