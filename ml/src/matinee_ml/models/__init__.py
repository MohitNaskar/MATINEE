"""Ranker Protocol — the interface that all models must satisfy."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class Ranker(Protocol):
    """Any recommender model must implement this interface.

    score_all(user_idx) → float array of shape (n_items,).
    Higher value = higher rank.  Items the user has seen in train will be
    excluded by the evaluation harness, not by the ranker itself.
    """

    def score_all(self, user_idx: int) -> np.ndarray:
        """Return scores for all n_items.  Shape: (n_items,)."""
        ...
