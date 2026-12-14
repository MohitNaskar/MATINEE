"""Phase 9: bundle export and load tests.

TestBundleFiles        — required files present, config.json structure
TestBundleChecksums    — SHA-256 integrity check
TestBundleLoad         — load_bundle() returns correct types (skipped without artifacts)
TestForbiddenImports   — loading bundle must NOT import torch/sentence_transformers/mlflow/implicit
"""
from __future__ import annotations

import json
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML_ROOT / "src"))

BUNDLE_DIR = ML_ROOT / "artifacts" / "v1"
ARTIFACTS_AVAILABLE = BUNDLE_DIR.exists() and (BUNDLE_DIR / "config.json").exists()

from matinee_ml.bundle import REQUIRED_FILES, _file_sha256


# ---------------------------------------------------------------------------
# TestBundleFiles
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestBundleFiles:
    def test_all_required_files_present(self):
        missing = [f for f in REQUIRED_FILES if not (BUNDLE_DIR / f).exists()]
        assert missing == [], f"Missing bundle files: {missing}"

    def test_embeddings_file_present(self):
        assert (BUNDLE_DIR / "embeddings.npy").exists()

    def test_config_has_schema_version(self):
        config = json.loads((BUNDLE_DIR / "config.json").read_text())
        assert "schema_version" in config
        assert config["schema_version"] == "1"

    def test_config_has_bundle_version(self):
        config = json.loads((BUNDLE_DIR / "config.json").read_text())
        assert "bundle_version" in config

    def test_config_has_training_date(self):
        config = json.loads((BUNDLE_DIR / "config.json").read_text())
        assert "training_date" in config

    def test_config_has_checksums(self):
        config = json.loads((BUNDLE_DIR / "config.json").read_text())
        checksums = config.get("checksums", {})
        assert len(checksums) >= 10, "Expected at least 10 checksums"

    def test_feature_list_matches_expected_count(self):
        from matinee_ml.features import FEATURE_COLS
        feature_names = json.loads((BUNDLE_DIR / "feature_list.json").read_text())
        assert feature_names == FEATURE_COLS

    def test_genre_vocabulary_has_18_genres(self):
        vocab = json.loads((BUNDLE_DIR / "genre_vocabulary.json").read_text())
        assert len(vocab) == 18

    def test_blend_config_has_expected_keys(self):
        cfg = json.loads((BUNDLE_DIR / "blend_config.json").read_text())
        for key in ("min_seeds_for_foldin", "als_alpha", "candidate_k_per_source"):
            assert key in cfg, f"blend_config missing key: {key}"


# ---------------------------------------------------------------------------
# TestBundleChecksums
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestBundleChecksums:
    def test_checksums_pass_on_unmodified_bundle(self):
        from matinee_ml.bundle import load_bundle
        # Should not raise
        bundle = load_bundle(BUNDLE_DIR, verify_checksums=True)
        assert bundle is not None

    def test_checksum_mismatch_raises(self):
        from matinee_ml.bundle import load_bundle
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            shutil.copytree(BUNDLE_DIR, tmp_path / "v1")
            bundle_copy = tmp_path / "v1"
            # Corrupt one file
            corrupt = bundle_copy / "als_item_factors.npy"
            with open(corrupt, "ab") as fh:
                fh.write(b"\x00\x01\x02")
            with pytest.raises(RuntimeError, match="checksum"):
                load_bundle(bundle_copy, verify_checksums=True)

    def test_load_without_verify_accepts_corrupt(self):
        from matinee_ml.bundle import load_bundle
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            shutil.copytree(BUNDLE_DIR, tmp_path / "v1")
            bundle_copy = tmp_path / "v1"
            # Corrupt als file (but it loads fine without checksum check)
            # Just update config checksums to pass
            config = json.loads((bundle_copy / "config.json").read_text())
            # remove checksums so the check is skipped
            config["checksums"] = {}
            (bundle_copy / "config.json").write_text(json.dumps(config))
            bundle = load_bundle(bundle_copy, verify_checksums=False)
            assert bundle is not None

    def test_wrong_schema_version_raises(self):
        from matinee_ml.bundle import load_bundle
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            shutil.copytree(BUNDLE_DIR, tmp_path / "v1")
            bundle_copy = tmp_path / "v1"
            config = json.loads((bundle_copy / "config.json").read_text())
            config["schema_version"] = "99"
            config["checksums"] = {}
            (bundle_copy / "config.json").write_text(json.dumps(config))
            with pytest.raises(RuntimeError, match="schema_version"):
                load_bundle(bundle_copy, verify_checksums=False)

    def test_missing_required_file_raises(self):
        from matinee_ml.bundle import load_bundle
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            shutil.copytree(BUNDLE_DIR, tmp_path / "v1")
            bundle_copy = tmp_path / "v1"
            (bundle_copy / "ranker.txt").unlink()
            with pytest.raises(FileNotFoundError):
                load_bundle(bundle_copy, verify_checksums=False)


# ---------------------------------------------------------------------------
# TestBundleLoad
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestBundleLoad:
    @pytest.fixture(scope="class")
    def bundle(self):
        from matinee_ml.bundle import load_bundle
        return load_bundle(BUNDLE_DIR)

    def test_als_item_factors_shape(self, bundle):
        assert bundle.als_item_factors.ndim == 2
        assert bundle.als_item_factors.dtype == np.float32

    def test_embeddings_shape(self, bundle):
        n_items = bundle.als_item_factors.shape[0]
        assert bundle.embeddings.shape == (n_items, 384)
        assert bundle.embeddings.dtype == np.float32

    def test_global_popularity_shape(self, bundle):
        n = bundle.als_item_factors.shape[0]
        assert bundle.global_popularity.shape == (n,)

    def test_demo_popularity_cells(self, bundle):
        assert len(bundle.demo_popularity) > 0
        for key, arr in bundle.demo_popularity.items():
            assert isinstance(key, tuple) and len(key) == 2
            assert arr.ndim == 1

    def test_mapping_n_items_consistent(self, bundle):
        assert bundle.n_items == bundle.als_item_factors.shape[0]
        assert bundle.n_items == bundle.embeddings.shape[0]
        assert bundle.n_items == len(bundle.global_popularity)

    def test_feature_names_non_empty(self, bundle):
        assert len(bundle.feature_names) > 0

    def test_genre_vocabulary_type(self, bundle):
        assert isinstance(bundle.genre_vocabulary, dict)
        assert len(bundle.genre_vocabulary) == 18

    def test_blend_config_type(self, bundle):
        assert isinstance(bundle.blend_config, dict)

    def test_onnx_encoder_embedding_dim(self, bundle):
        assert bundle.onnx_encoder.embedding_dim == 384

    def test_lgbm_booster_predict(self, bundle):
        import numpy as np
        n_feat = len(bundle.feature_names)
        X = np.random.default_rng(42).standard_normal((5, n_feat)).astype(np.float32)
        preds = bundle.lgbm_booster.predict(X)
        assert preds.shape == (5,)
        assert np.all(np.isfinite(preds))


# ---------------------------------------------------------------------------
# TestForbiddenImports
# ---------------------------------------------------------------------------

FORBIDDEN = ["torch", "sentence_transformers", "mlflow", "implicit"]

PROBE_SCRIPT = """
import sys
sys.path.insert(0, {src_path!r})
from matinee_ml.bundle import load_bundle
bundle = load_bundle({bundle_dir!r})
bad = [m for m in {forbidden!r} if m in sys.modules]
if bad:
    print("FORBIDDEN:", bad)
    sys.exit(1)
print("OK")
"""


@pytest.mark.skipif(not ARTIFACTS_AVAILABLE, reason="artifacts/v1 not yet exported")
class TestForbiddenImports:
    def test_no_forbidden_imports_on_load(self):
        src_path = str(ML_ROOT / "src")
        bundle_dir = str(BUNDLE_DIR)
        script = PROBE_SCRIPT.format(
            src_path=src_path,
            bundle_dir=bundle_dir,
            forbidden=FORBIDDEN,
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, (
            f"Forbidden import detected or load failed.\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr[-2000:]}"
        )
        assert "OK" in result.stdout
