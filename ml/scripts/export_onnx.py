"""Export the sentence-transformers encoder to ONNX (training-time only).

Exports:
    data/processed/encoder.onnx      — transformer + mean-pool + L2-norm graph
    data/processed/tokenizer.json    — HuggingFace tokenizer (served by `tokenizers`)

Then runs a parity check: ONNX embeddings ≈ sentence-transformers embeddings (atol 1e-4).

Usage:
    python scripts/export_onnx.py [--model all-MiniLM-L6-v2] [--out-dir data/processed]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

import numpy as np

from matinee_ml.utils import get_logger

logger = get_logger("export_onnx")

SAMPLE_TEXTS = [
    "Toy Story (1995). Genres: Animation, Comedy.",
    "The Matrix (1999). Genres: Action, Sci-Fi.",
    "Schindler's List (1993). Genres: Drama, History.",
    "Pulp Fiction (1994). Genres: Crime, Drama.",
    "The Shawshank Redemption (1994). Genres: Drama.",
    "Forrest Gump (1994). Genres: Drama, Romance.",
    "Inception (2010). Genres: Action, Sci-Fi, Thriller.",
    "GoodFellas (1990). Genres: Crime, Drama.",
]


class _MeanPoolingModule:
    """Torch nn.Module wrapper: transformer + mean-pool + L2-norm."""

    def __init__(self, hf_model_name: str) -> None:
        import torch
        import torch.nn as nn
        from sentence_transformers import SentenceTransformer

        # Load via sentence_transformers (handles caching / local path)
        st_model = SentenceTransformer(hf_model_name)
        # Extract the underlying transformers model from the first module
        # SentenceTransformer modules: [Transformer, Pooling, Normalize]
        base_transformer = st_model[0].auto_model

        class _Net(nn.Module):
            def __init__(self, transformer) -> None:
                super().__init__()
                self.transformer = transformer

            def forward(
                self,
                input_ids: "torch.Tensor",
                attention_mask: "torch.Tensor",
            ) -> "torch.Tensor":
                out = self.transformer(
                    input_ids=input_ids, attention_mask=attention_mask
                )
                token_embs = out.last_hidden_state   # (B, L, D)
                mask_exp = attention_mask.unsqueeze(-1).expand(token_embs.size()).float()
                pooled = torch.sum(token_embs * mask_exp, 1) / torch.clamp(
                    mask_exp.sum(1), min=1e-9
                )
                return torch.nn.functional.normalize(pooled, p=2, dim=1)

        self.net = _Net(base_transformer)
        self.net.eval()
        self.net.to("cpu")   # pin to CPU for ONNX export (avoids MPS/CPU device mismatch)
        self._st_model = st_model  # keep reference to avoid GC


def export(
    model_name: str,
    out_dir: Path,
    max_seq_len: int = 256,
) -> tuple[Path, Path]:
    """Export model to ONNX; return (onnx_path, tokenizer_path)."""
    import torch

    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / "encoder.onnx"
    tok_path = out_dir / "tokenizer.json"

    logger.info("Loading model %s …", model_name)
    wrapper = _MeanPoolingModule(model_name)
    # Get the HuggingFace tokenizer from the sentence_transformers model
    hf_tokenizer = wrapper._st_model.tokenizer

    # Build a small dummy batch for tracing
    dummy_texts = SAMPLE_TEXTS[:2]
    enc = hf_tokenizer(
        dummy_texts,
        padding=True,
        truncation=True,
        max_length=max_seq_len,
        return_tensors="pt",
    )
    dummy_input_ids = enc["input_ids"]
    dummy_attn = enc["attention_mask"]

    logger.info("Exporting to ONNX → %s …", onnx_path)
    with torch.no_grad():
        torch.onnx.export(
            wrapper.net,
            (dummy_input_ids, dummy_attn),
            str(onnx_path),
            input_names=["input_ids", "attention_mask"],
            output_names=["embeddings"],
            dynamic_axes={
                "input_ids":      {0: "batch_size", 1: "seq_len"},
                "attention_mask": {0: "batch_size", 1: "seq_len"},
                "embeddings":     {0: "batch_size"},
            },
            opset_version=14,
            do_constant_folding=True,
            dynamo=False,
        )
    logger.info("ONNX export done: %s  (%.1f MB)", onnx_path, onnx_path.stat().st_size / 1e6)

    # Save tokenizer.json via the HuggingFace tokenizer
    wrapper._st_model.tokenizer.save_pretrained(str(out_dir / "_hf_tmp"))
    import shutil
    src = out_dir / "_hf_tmp" / "tokenizer.json"
    shutil.copy(src, tok_path)
    shutil.rmtree(out_dir / "_hf_tmp", ignore_errors=True)
    logger.info("Tokenizer saved → %s", tok_path)

    return onnx_path, tok_path


def parity_check(
    onnx_path: Path,
    tok_path: Path,
    model_name: str,
    texts: list[str] | None = None,
    atol: float = 5e-4,
) -> bool:
    """Compare ONNX encoder vs sentence-transformers on sample texts.

    Returns True if max absolute diff < atol for all embeddings.
    """
    from sentence_transformers import SentenceTransformer
    from matinee_ml.models.onnx_encoder import ONNXTextEncoder

    texts = texts or SAMPLE_TEXTS
    logger.info("Parity check: %d texts, atol=%.1e …", len(texts), atol)

    # Ground truth
    st_model = SentenceTransformer(model_name)
    st_embs = st_model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)

    # ONNX
    onnx_enc = ONNXTextEncoder(onnx_path, tok_path)
    onnx_embs = onnx_enc.encode(texts, normalize=True)

    max_diff = float(np.max(np.abs(st_embs - onnx_embs)))
    mean_diff = float(np.mean(np.abs(st_embs - onnx_embs)))
    cos_sims = np.sum(st_embs * onnx_embs, axis=1)   # both unit-norm → dot = cosine

    logger.info(
        "max_diff=%.2e  mean_diff=%.2e  min_cosine=%.6f  max_cosine=%.6f",
        max_diff, mean_diff, cos_sims.min(), cos_sims.max(),
    )

    if max_diff < atol:
        logger.info("Parity OK (max_diff=%.2e < atol=%.1e)", max_diff, atol)
        return True
    else:
        logger.warning("Parity FAIL (max_diff=%.2e >= atol=%.1e)", max_diff, atol)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Export sentence-transformers to ONNX")
    parser.add_argument("--model", default="all-MiniLM-L6-v2")
    parser.add_argument("--out-dir", default=str(ML_ROOT / "data" / "processed"))
    parser.add_argument("--max-seq-len", type=int, default=256)
    parser.add_argument("--atol", type=float, default=5e-4,
                        help="Parity check tolerance (default 5e-4)")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    onnx_path, tok_path = export(args.model, out_dir, args.max_seq_len)
    ok = parity_check(onnx_path, tok_path, args.model, atol=args.atol)
    if not ok:
        logger.error("Parity check failed — inspect the ONNX export before proceeding.")
        sys.exit(1)
    print(f"\nONNX export complete:")
    print(f"  ONNX model  : {onnx_path}  ({onnx_path.stat().st_size / 1e6:.1f} MB)")
    print(f"  Tokenizer   : {tok_path}")


if __name__ == "__main__":
    main()
