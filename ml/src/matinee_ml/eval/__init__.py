"""Evaluation harness: full-catalogue ranking protocol with bootstrap CIs.

Protocol (D-11):
- Full ranking over all items the user has NOT rated in train (no sampled negatives).
- Relevance = held-out liked items (rating >= threshold) in the target split.
- Skip users with 0 relevant held-out items; count them.
- Mean metrics with 95% bootstrap CI over users.
- MLflow logging: params, per-k metrics, dataset hash, git commit, config, per-user parquet.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from matinee_ml.metrics import (
    catalogue_coverage_at_k,
    compute_metrics,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Ranking helper
# ---------------------------------------------------------------------------

def rank_items(
    scores: np.ndarray,
    exclude_indices: np.ndarray | set[int],
    k: int,
) -> np.ndarray:
    """Return top-k item indices sorted by score (descending), after exclusions.

    scores: float array of shape (n_items,)
    exclude_indices: item indices to exclude (user's train items)
    k: cutoff; if fewer items remain after exclusion, returns all of them
    """
    if isinstance(exclude_indices, set):
        exclude_arr = np.array(list(exclude_indices), dtype=np.int32)
    else:
        exclude_arr = np.asarray(exclude_indices, dtype=np.int32)

    masked = scores.copy()
    if len(exclude_arr):
        masked[exclude_arr] = -np.inf

    n_available = int((masked > -np.inf).sum())
    effective_k = min(k, n_available)
    if effective_k == 0:
        return np.empty(0, dtype=np.int32)

    # argpartition is O(n) + O(k log k) sort of the partition
    top_idx = np.argpartition(masked, -effective_k)[-effective_k:]
    top_idx = top_idx[np.argsort(masked[top_idx])[::-1]]
    return top_idx.astype(np.int32)


# ---------------------------------------------------------------------------
# Bootstrap CI
# ---------------------------------------------------------------------------

def bootstrap_mean_ci(
    values: np.ndarray,
    n_bootstrap: int = 500,
    ci_level: float = 0.95,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Return (mean, ci_lower, ci_upper) using percentile bootstrap."""
    rng = np.random.default_rng(seed)
    n = len(values)
    if n == 0:
        return 0.0, 0.0, 0.0
    means = np.empty(n_bootstrap)
    for i in range(n_bootstrap):
        sample = rng.choice(values, size=n, replace=True)
        means[i] = sample.mean()
    alpha = (1 - ci_level) / 2
    lower = float(np.percentile(means, alpha * 100))
    upper = float(np.percentile(means, (1 - alpha) * 100))
    return float(values.mean()), lower, upper


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class EvalResult:
    """Holds per-user metrics and aggregated statistics."""

    model_name: str
    split_name: str
    k_list: list[int]
    per_user: pd.DataFrame  # columns: user_id, ndcg@k, recall@k, ... for each k
    summary: dict[str, tuple[float, float, float]]  # metric → (mean, ci_lo, ci_hi)
    coverage: dict[int, float]  # k → catalogue coverage
    n_users_evaluated: int
    n_users_skipped: int  # no relevant held-out items

    def print_table(self) -> None:
        """Pretty-print results to stdout."""
        print(f"\n── Evaluation: {self.model_name} on {self.split_name} ──────────────────")
        print(f"Users evaluated: {self.n_users_evaluated:,}  skipped: {self.n_users_skipped:,}")
        header = f"{'Metric':<22}" + "".join(f"  {'@'+str(k):>10}" for k in self.k_list)
        print(header)
        print("-" * len(header))
        metrics_base = ["ndcg", "recall", "hit_rate", "map"]
        for metric in metrics_base:
            row = f"{metric:<22}"
            for k in self.k_list:
                key = f"{metric}@{k}"
                if key in self.summary:
                    mean, lo, hi = self.summary[key]
                    row += f"  {mean:>6.4f}"
                else:
                    row += f"  {'–':>6}"
            print(row)
        # Coverage
        cov_row = f"{'coverage':<22}"
        for k in self.k_list:
            cov_row += f"  {self.coverage.get(k, 0.0):>6.4f}"
        print(cov_row)
        # CI note
        print("\n  (values are mean; CI available in .summary[metric][1:3])")
        print("─" * len(header))


# ---------------------------------------------------------------------------
# Main evaluation function
# ---------------------------------------------------------------------------

def evaluate_recommender(
    score_fn: Callable[[int], np.ndarray],
    train_df: pd.DataFrame,
    target_df: pd.DataFrame,
    mapping,  # IdMapping
    pop_counts: pd.Series | None = None,
    k_list: list[int] | None = None,
    liked_threshold: int = 4,
    model_name: str = "unknown",
    split_name: str = "validation",
    n_bootstrap: int = 500,
    seed: int = 42,
) -> EvalResult:
    """Run the full-catalogue evaluation protocol.

    score_fn(user_idx) → np.ndarray of shape (n_items,) with scores for all items.
    Higher score = higher rank.
    """
    if k_list is None:
        k_list = [10, 50, 100]

    max_k = max(k_list)

    # Build lookup structures from train and target
    train_items_per_user: dict[int, set[int]] = {}
    for uid, mid in zip(train_df["user_id"], train_df["movie_id"]):
        if uid not in mapping.user_id2idx:
            continue
        u_idx = mapping.user_id2idx[uid]
        m_idx = mapping.movie_id2idx.get(mid)
        if m_idx is not None:
            train_items_per_user.setdefault(u_idx, set()).add(m_idx)

    # Build relevance sets per user (item_idx → 1) and graded (item_idx → gain)
    relevant_per_user: dict[int, set[int]] = {}
    relevance_graded_per_user: dict[int, dict[int, float]] = {}
    for uid, mid, rating in zip(
        target_df["user_id"], target_df["movie_id"], target_df["rating"]
    ):
        if uid not in mapping.user_id2idx:
            continue
        u_idx = mapping.user_id2idx[uid]
        m_idx = mapping.movie_id2idx.get(mid)
        if m_idx is None:
            continue
        if rating >= liked_threshold:
            relevant_per_user.setdefault(u_idx, set()).add(m_idx)
        # Graded gain: 1 for threshold, 2 for threshold+1, etc.
        gain = max(0.0, float(rating - liked_threshold + 1))
        if gain > 0:
            relevance_graded_per_user.setdefault(u_idx, {})[m_idx] = gain

    # Prepare pop_counts as a numpy array indexed by item_idx
    pop_arr: np.ndarray | None = None
    if pop_counts is not None:
        pop_arr = np.zeros(mapping.n_items, dtype=np.float32)
        for mid, cnt in pop_counts.items():
            m_idx = mapping.movie_id2idx.get(int(mid))
            if m_idx is not None:
                pop_arr[m_idx] = float(cnt)

    # Evaluate
    warm_user_indices = sorted(
        set(train_items_per_user.keys()) & set(relevant_per_user.keys())
    )

    per_user_records: list[dict] = []
    all_top_k: dict[int, list[np.ndarray]] = {k: [] for k in k_list}
    n_skipped = 0

    for u_idx in warm_user_indices:
        rel = relevant_per_user.get(u_idx, set())
        if not rel:
            n_skipped += 1
            continue

        exclude = train_items_per_user.get(u_idx, set())
        scores = score_fn(u_idx)
        ranked = rank_items(scores, exclude, max_k)
        rel_graded = relevance_graded_per_user.get(u_idx)

        record: dict = {"user_idx": u_idx}
        for k in k_list:
            rk = ranked[:k]
            m = compute_metrics(rk, rel, rel_graded, pop_arr)
            for metric, val in m.items():
                record[f"{metric}@{k}"] = val
            all_top_k[k].append(rk)
        per_user_records.append(record)

    n_evaluated = len(per_user_records)
    logger.info(
        "%s on %s: %d users evaluated, %d skipped",
        model_name, split_name, n_evaluated, n_skipped,
    )

    per_user_df = pd.DataFrame(per_user_records)

    # Aggregate: mean + bootstrap CI
    summary: dict[str, tuple[float, float, float]] = {}
    metric_names = ["ndcg", "recall", "hit_rate", "map", "ndcg_graded", "avg_pop"]
    for metric in metric_names:
        for k in k_list:
            col = f"{metric}@{k}"
            if col in per_user_df.columns:
                vals = per_user_df[col].to_numpy(dtype=float)
                summary[col] = bootstrap_mean_ci(vals, n_bootstrap, seed=seed)

    # Catalogue coverage
    coverage = {
        k: catalogue_coverage_at_k(all_top_k[k], mapping.n_items)
        for k in k_list
    }

    return EvalResult(
        model_name=model_name,
        split_name=split_name,
        k_list=k_list,
        per_user=per_user_df,
        summary=summary,
        coverage=coverage,
        n_users_evaluated=n_evaluated,
        n_users_skipped=n_skipped,
    )


# ---------------------------------------------------------------------------
# MLflow logging
# ---------------------------------------------------------------------------

def log_to_mlflow(
    result: EvalResult,
    params: dict | None = None,
    data_hash: str = "",
    git_commit: str = "",
    config_path: str = "",
    artifacts_dir: str | None = None,
    experiment_name: str = "matinee_recommender",
    tracking_uri: str = "./mlruns",
) -> None:
    """Log evaluation result to a local MLflow run.

    Silently skips if mlflow is not installed (mlflow is a TRAINING-ONLY dep).
    """
    try:
        import mlflow
    except ImportError:
        logger.warning("mlflow not installed — skipping MLflow logging")
        return

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    with mlflow.start_run(run_name=f"{result.model_name}_{result.split_name}"):
        # Params
        mlflow.log_param("model", result.model_name)
        mlflow.log_param("split", result.split_name)
        mlflow.log_param("k_list", str(result.k_list))
        mlflow.log_param("n_users_evaluated", result.n_users_evaluated)
        mlflow.log_param("n_users_skipped", result.n_users_skipped)
        mlflow.log_param("data_hash", data_hash[:16] if data_hash else "")
        mlflow.log_param("git_commit", git_commit[:8] if git_commit else "")
        if config_path:
            mlflow.log_param("config_path", config_path)
        if params:
            mlflow.log_params({str(k): str(v) for k, v in params.items()})

        # Metrics — MLflow forbids '@' in names; replace with '_at_'
        for key, (mean, lo, hi) in result.summary.items():
            mlflow_key = key.replace("@", "_at_")
            mlflow.log_metric(mlflow_key, mean)
            mlflow.log_metric(f"{mlflow_key}_ci_lo", lo)
            mlflow.log_metric(f"{mlflow_key}_ci_hi", hi)
        for k, cov in result.coverage.items():
            mlflow.log_metric(f"coverage_at_{k}", cov)

        # Per-user metrics parquet artifact
        if artifacts_dir and not result.per_user.empty:
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "per_user_metrics.parquet"
                result.per_user.to_parquet(p, index=False)
                mlflow.log_artifact(str(p), artifact_path="per_user")

        if config_path and config_path.endswith(".yaml"):
            try:
                mlflow.log_artifact(config_path, artifact_path="config")
            except Exception:
                pass


def _git_commit() -> str:
    try:
        import subprocess
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip()[:40]
    except Exception:
        return ""
