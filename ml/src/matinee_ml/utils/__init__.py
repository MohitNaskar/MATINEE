"""Shared utilities: seeds, logging, file hashing."""
from __future__ import annotations

import hashlib
import logging
import os
import random
from pathlib import Path

import numpy as np


def seed_everything(seed: int = 42) -> None:
    """Set all RNG seeds for reproducibility."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    # torch and other libs are intentionally not imported here (serving-safe module)


def get_logger(name: str) -> logging.Logger:
    """Return a logger with a standard format."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        handler.setFormatter(logging.Formatter(fmt, datefmt="%H:%M:%S"))
        logger.addHandler(handler)
    return logger


def file_hash(path: Path | str, n_bytes: int = 10_000) -> str:
    """SHA-256 of the first `n_bytes` of a file (fast but stable fingerprint)."""
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        h.update(f.read(n_bytes))
    return h.hexdigest()


def sha256_file(path: Path | str) -> str:
    """Full SHA-256 of an entire file (used for bundle checksums)."""
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
