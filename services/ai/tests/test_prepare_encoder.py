import hashlib
import json

import pytest

from training import prepare_encoder


@pytest.fixture
def preparation(monkeypatch, tmp_path):
    config = {
        "model_id": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "revision": "test-revision",
    }
    config_path = tmp_path / "encoder-config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(prepare_encoder, "ROOT", tmp_path)
    monkeypatch.setattr(prepare_encoder, "CONFIG_PATH", config_path)
    return tmp_path, config


@pytest.mark.parametrize("backend", ["pytorch", "onnx"])
def test_prepare_backend_files_and_manifest(monkeypatch, preparation, backend):
    root, config = preparation
    calls = []

    def download(**options):
        calls.append(options)
        for name in options["allow_patterns"]:
            path = options["local_dir"] / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode("utf-8"))

    monkeypatch.setattr(prepare_encoder, "snapshot_download", download)
    # No option must preserve the original PyTorch preparation command.
    prepare_encoder.main([] if backend == "pytorch" else ["--backend", backend])

    folder = root / "artifacts/releases/encoders/test-revision" / backend
    weight = "model.safetensors" if backend == "pytorch" else "onnx/model.onnx"
    expected_files = set(prepare_encoder.COMMON_FILES) | {weight}
    assert len(calls) == 1
    assert calls[0]["repo_id"] == config["model_id"]
    assert calls[0]["revision"] == config["revision"]
    assert calls[0]["local_dir"] == folder
    assert set(calls[0]["allow_patterns"]) == expected_files

    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["backend"] == backend
    assert manifest["revision"] == config["revision"]
    assert set(manifest["files_sha256"]) == expected_files
    for name, checksum in manifest["files_sha256"].items():
        assert checksum == hashlib.sha256(name.encode("utf-8")).hexdigest()

    other_backend = "onnx" if backend == "pytorch" else "pytorch"
    assert not (folder.parent / other_backend).exists()


@pytest.mark.parametrize("backend", ["pytorch", "onnx"])
def test_missing_weight_does_not_create_manifest(monkeypatch, preparation, backend):
    root, _ = preparation

    def download(**options):
        for name in prepare_encoder.COMMON_FILES:
            path = options["local_dir"] / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"test configuration")

    monkeypatch.setattr(prepare_encoder, "snapshot_download", download)

    with pytest.raises(FileNotFoundError, match="Missing model file"):
        prepare_encoder.main(["--backend", backend])

    folder = root / "artifacts/releases/encoders/test-revision" / backend
    assert not (folder / "manifest.json").exists()
