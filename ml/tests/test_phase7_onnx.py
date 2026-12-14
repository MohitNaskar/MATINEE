"""Phase 7: ONNX encoder tests.

TestONNXTextEncoder   — shape, dtype, unit norm, single text, batch consistency
TestONNXParity        — ONNX vs sentence-transformers cosine > 0.9999 (requires
                        encoder.onnx + tokenizer.json in data/processed/)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

ONNX_PATH = ML_ROOT / "data" / "processed" / "encoder.onnx"
TOK_PATH  = ML_ROOT / "data" / "processed" / "tokenizer.json"
ARTIFACTS_AVAILABLE = ONNX_PATH.exists() and TOK_PATH.exists()

SAMPLE_TEXTS = [
    "Toy Story (1995). Genres: Animation, Comedy.",
    "The Matrix (1999). Genres: Action, Sci-Fi.",
    "Schindler's List (1993). Genres: Drama, History.",
    "Pulp Fiction (1994). Genres: Crime, Drama.",
]


# ---------------------------------------------------------------------------
# TestONNXTextEncoder — requires artifacts
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="encoder.onnx not yet exported")
class TestONNXTextEncoder:
    @pytest.fixture(scope="class")
    def encoder(self):
        from matinee_ml.models.onnx_encoder import ONNXTextEncoder
        return ONNXTextEncoder(ONNX_PATH, TOK_PATH)

    def test_output_shape(self, encoder):
        embs = encoder.encode(SAMPLE_TEXTS)
        assert embs.shape == (len(SAMPLE_TEXTS), 384)

    def test_output_dtype(self, encoder):
        embs = encoder.encode(SAMPLE_TEXTS)
        assert embs.dtype == np.float32

    def test_unit_norm(self, encoder):
        embs = encoder.encode(SAMPLE_TEXTS, normalize=True)
        norms = np.linalg.norm(embs, axis=1)
        np.testing.assert_allclose(norms, 1.0, atol=1e-5)

    def test_no_normalize_flag(self, encoder):
        embs_norm = encoder.encode(SAMPLE_TEXTS, normalize=True)
        embs_raw  = encoder.encode(SAMPLE_TEXTS, normalize=False)
        # They should differ (unless all norms happen to be 1.0 exactly)
        # Just check raw embeddings are finite and non-trivial
        assert np.all(np.isfinite(embs_raw))
        assert np.any(embs_raw != embs_norm)

    def test_single_text(self, encoder):
        embs = encoder.encode(["single text"])
        assert embs.shape == (1, 384)
        norms = np.linalg.norm(embs, axis=1)
        np.testing.assert_allclose(norms, 1.0, atol=1e-5)

    def test_batch_consistency(self, encoder):
        """Single text encoding should match the same text in a batch."""
        single = encoder.encode([SAMPLE_TEXTS[0]])
        batch  = encoder.encode(SAMPLE_TEXTS)
        np.testing.assert_allclose(single[0], batch[0], atol=1e-5)

    def test_different_texts_different_embeddings(self, encoder):
        embs = encoder.encode(SAMPLE_TEXTS[:2])
        # Two semantically different texts should not be identical
        assert not np.allclose(embs[0], embs[1])

    def test_embedding_dim_property(self, encoder):
        assert encoder.embedding_dim == 384


# ---------------------------------------------------------------------------
# TestONNXParity — ONNX vs sentence-transformers
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="encoder.onnx not yet exported")
class TestONNXParity:
    @pytest.fixture(scope="class")
    def both_encoders(self):
        from sentence_transformers import SentenceTransformer
        from matinee_ml.models.onnx_encoder import ONNXTextEncoder
        st = SentenceTransformer("all-MiniLM-L6-v2")
        onnx = ONNXTextEncoder(ONNX_PATH, TOK_PATH)
        return st, onnx

    def test_cosine_similarity_above_threshold(self, both_encoders):
        """ONNX embeddings must be near-identical to sentence-transformers (cosine > 0.9999)."""
        st, onnx = both_encoders
        st_embs   = st.encode(SAMPLE_TEXTS, normalize_embeddings=True, convert_to_numpy=True)
        onnx_embs = onnx.encode(SAMPLE_TEXTS, normalize=True)
        cosines = np.sum(st_embs * onnx_embs, axis=1)
        assert cosines.min() > 0.9999, (
            f"Min cosine similarity {cosines.min():.6f} < 0.9999 — ONNX export drift"
        )

    def test_max_abs_diff_below_threshold(self, both_encoders):
        st, onnx = both_encoders
        st_embs   = st.encode(SAMPLE_TEXTS, normalize_embeddings=True, convert_to_numpy=True)
        onnx_embs = onnx.encode(SAMPLE_TEXTS, normalize=True)
        max_diff = float(np.max(np.abs(st_embs - onnx_embs)))
        assert max_diff < 5e-4, f"Max absolute diff {max_diff:.2e} >= 5e-4"

    def test_ranking_order_preserved(self, both_encoders):
        """Top-5 nearest neighbours must match between ONNX and sentence-transformers."""
        st, onnx = both_encoders
        queries = SAMPLE_TEXTS[:2]
        corpus  = SAMPLE_TEXTS[2:]
        st_q   = st.encode(queries,   normalize_embeddings=True, convert_to_numpy=True)
        st_c   = st.encode(corpus,    normalize_embeddings=True, convert_to_numpy=True)
        onnx_q = onnx.encode(queries, normalize=True)
        onnx_c = onnx.encode(corpus,  normalize=True)
        st_order   = np.argsort(st_q   @ st_c.T,   axis=1)[:, ::-1]
        onnx_order = np.argsort(onnx_q @ onnx_c.T, axis=1)[:, ::-1]
        np.testing.assert_array_equal(st_order, onnx_order)
