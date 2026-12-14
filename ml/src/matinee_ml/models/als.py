"""ALS collaborative filtering using the implicit library.

Confirmed API (implicit 0.7.3):
  - fit(user_items): (n_users, n_items) CSR with confidence values
  - Values are treated as: C_{ui} = 1 + alpha * user_items[u,i]
  - user_factors: (n_users, factors), item_factors: (n_items, factors)
  - score(user_idx) = user_factors[user_idx] @ item_factors.T
"""
from __future__ import annotations

import logging
import os

import numpy as np
from scipy.sparse import csr_matrix

logger = logging.getLogger(__name__)

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # avoid BLAS threading warning


class ALSRanker:
    """Wraps an implicit ALS model behind the Ranker Protocol."""

    def __init__(self, user_factors: np.ndarray, item_factors: np.ndarray) -> None:
        self._uf = user_factors.astype(np.float32)   # (n_users, factors)
        self._if = item_factors.astype(np.float32)   # (n_items, factors)

    @classmethod
    def fit(
        cls,
        train_csr: csr_matrix,
        factors: int = 128,
        regularization: float = 0.01,
        iterations: int = 20,
        alpha: float = 40.0,
        seed: int = 42,
        show_progress: bool = False,
    ) -> "ALSRanker":
        """Train ALS on the train matrix (confidence = 1 + alpha * rating value).

        train_csr: (n_users, n_items) with values 0–5 (ratings) or 0/1 (liked).
        alpha: confidence scale; final confidence C_{ui} = 1 + alpha * train_csr[u,i].
        """
        import implicit

        model = implicit.als.AlternatingLeastSquares(
            factors=factors,
            regularization=regularization,
            iterations=iterations,
            alpha=alpha,
            use_gpu=False,
            random_state=seed,
        )
        model.fit(train_csr.astype(np.float32), show_progress=show_progress)
        return cls(model.user_factors, model.item_factors)

    def score_all(self, user_idx: int) -> np.ndarray:
        return self._uf[user_idx] @ self._if.T

    @property
    def n_users(self) -> int:
        return self._uf.shape[0]

    @property
    def n_items(self) -> int:
        return self._if.shape[0]

    @property
    def n_factors(self) -> int:
        return self._uf.shape[1]


def tune_als(
    train_csr: csr_matrix,
    val_df,
    train_df,
    mapping,
    pop_counts,
    liked_threshold: int = 4,
    k_list: list[int] | None = None,
    n_bootstrap: int = 200,
    seed: int = 42,
    tracking_uri: str = "./mlruns",
    experiment_name: str = "matinee_recommender",
    max_trials: int = 20,
) -> tuple[ALSRanker, dict]:
    """Grid-search ALS hyperparameters, logging every trial to MLflow.

    Returns (best_ranker, best_params).
    """
    import itertools
    from matinee_ml.eval import evaluate_recommender, _git_commit

    if k_list is None:
        k_list = [10, 50, 100]

    # Tuning grid — 18 total combinations (≤ max_trials)
    grid = list(
        itertools.product(
            [64, 128, 256],       # factors
            [0.01, 0.1],          # regularization
            [20],                 # iterations (single value: enough for small grid)
            [10.0, 40.0, 100.0],  # alpha
        )
    )[:max_trials]

    best_ndcg = -1.0
    best_params: dict = {}
    best_ranker: ALSRanker | None = None

    try:
        import mlflow
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(experiment_name)
        use_mlflow = True
    except ImportError:
        use_mlflow = False

    primary_k = k_list[0]

    for i, (factors, reg, iters, alpha) in enumerate(grid):
        trial_params = dict(
            factors=factors, regularization=reg, iterations=iters, alpha=alpha
        )
        logger.info(
            "Trial %d/%d: factors=%d reg=%.3f iters=%d alpha=%.1f",
            i + 1, len(grid), factors, reg, iters, alpha,
        )
        ranker = ALSRanker.fit(
            train_csr,
            factors=factors,
            regularization=reg,
            iterations=iters,
            alpha=alpha,
            seed=seed,
            show_progress=False,
        )
        result = evaluate_recommender(
            score_fn=ranker.score_all,
            train_df=train_df,
            target_df=val_df,
            mapping=mapping,
            pop_counts=pop_counts,
            k_list=[primary_k],
            liked_threshold=liked_threshold,
            model_name=f"als_trial_{i}",
            split_name="validation",
            n_bootstrap=n_bootstrap,
            seed=seed,
        )
        ndcg = result.summary.get(f"ndcg@{primary_k}", (0.0,))[0]

        if use_mlflow:
            import os as _os
            _os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
            with mlflow.start_run(run_name=f"als_tune_trial_{i}"):
                mlflow.log_params({str(k): str(v) for k, v in trial_params.items()})
                mlflow.log_params({"trial": i, "git_commit": _git_commit()[:8]})
                mlflow.log_metric(f"ndcg_at_{primary_k}", ndcg)

        logger.info("  NDCG@%d = %.4f", primary_k, ndcg)
        if ndcg > best_ndcg:
            best_ndcg = ndcg
            best_params = trial_params
            best_ranker = ranker

    logger.info("Best ALS: %s → NDCG@%d = %.4f", best_params, primary_k, best_ndcg)
    assert best_ranker is not None
    return best_ranker, best_params
