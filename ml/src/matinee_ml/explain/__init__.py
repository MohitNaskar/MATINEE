"""Explanation layer for recommendation reasons."""
from .evidence import Evidence, build_evidence, scores_to_percentiles
from .llm import LLMClient, LLMRewriter
from .templates import generate_reason

__all__ = [
    "Evidence",
    "build_evidence",
    "scores_to_percentiles",
    "generate_reason",
    "LLMClient",
    "LLMRewriter",
]
