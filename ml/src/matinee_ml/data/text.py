"""Build text representations of films for content embeddings."""
from __future__ import annotations

import pandas as pd


def build_film_text(
    movies: pd.DataFrame,
    template: str = "{title} ({year}). Genres: {genres}. {plot}",
    template_no_plot: str = "{title} ({year}). Genres: {genres}.",
) -> pd.Series:
    """Return a Series of text strings, one per film (indexed by movie_id).

    Falls back to `template_no_plot` when plot is missing or empty.
    """
    texts: list[str] = []
    for _, row in movies.iterrows():
        title = str(row.get("title", "")) or str(row.get("title_raw", ""))
        year_val = row.get("year", None)
        year = str(int(year_val)) if pd.notna(year_val) else "unknown"
        genres_raw = row.get("genres", [])
        if isinstance(genres_raw, list):
            genres = ", ".join(genres_raw)
        else:
            genres = str(genres_raw)

        plot = str(row.get("plot", "") or "").strip()
        if plot:
            text = template.format(title=title, year=year, genres=genres, plot=plot)
        else:
            text = template_no_plot.format(title=title, year=year, genres=genres)
        texts.append(text)

    return pd.Series(texts, index=movies["movie_id"].values, name="text")
