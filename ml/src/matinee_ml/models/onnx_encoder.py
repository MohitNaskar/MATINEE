"""Serving-safe ONNX text encoder — no torch, no sentence-transformers.

Deps (serving extras only): onnxruntime, tokenizers, numpy.

Usage::

    enc = ONNXTextEncoder("artifacts/v1/encoder.onnx", "artifacts/v1/tokenizer.json")
    embeddings = enc.encode(["Toy Story (1995). Genres: Animation.", ...])
    # → float32 array, shape (n, 384), L2-normalised
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

_MAX_SEQ_LEN_DEFAULT = 256


class ONNXTextEncoder:
    """Encode text to L2-normalised float32 embeddings via ONNX Runtime.

    Implements the same pipeline as sentence-transformers all-MiniLM-L6-v2:
      tokenize → transformer → mean-pool (attention-weighted) → L2-normalise

    Mean pooling and L2-normalisation are part of the exported ONNX graph,
    so this class only handles tokenization and batched ONNX inference.
    """

    def __init__(
        self,
        onnx_path: str | Path,
        tokenizer_path: str | Path,
        max_seq_len: int = _MAX_SEQ_LEN_DEFAULT,
        providers: list[str] | None = None,
    ) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        providers = providers or ["CPUExecutionProvider"]
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1

        self._session = ort.InferenceSession(
            str(onnx_path), sess_options=opts, providers=providers
        )
        self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self._tokenizer.enable_truncation(max_length=max_seq_len)
        self._tokenizer.enable_padding(
            pad_id=0, pad_token="[PAD]", length=None  # pad to longest in batch
        )
        self._max_seq_len = max_seq_len

    @property
    def embedding_dim(self) -> int:
        output_shape = self._session.get_outputs()[0].shape
        return int(output_shape[-1])

    def encode(
        self,
        texts: list[str],
        batch_size: int = 256,
        normalize: bool = True,
    ) -> np.ndarray:
        """Return float32 (n_texts, dim) embeddings, L2-normalised by default."""
        all_embs: list[np.ndarray] = []

        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            encoded = self._tokenizer.encode_batch(batch)

            input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
            attn_mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)

            outputs = self._session.run(
                None,
                {"input_ids": input_ids, "attention_mask": attn_mask},
            )
            embs = outputs[0].astype(np.float32)   # (batch, dim)
            all_embs.append(embs)

        result = np.vstack(all_embs)

        if normalize:
            norms = np.linalg.norm(result, axis=1, keepdims=True)
            norms = np.where(norms == 0, 1.0, norms)
            result /= norms

        return result
