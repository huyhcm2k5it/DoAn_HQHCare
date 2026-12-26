"""Compare local ONNX sentence vectors with the saved PyTorch samples."""

import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import numpy as np

from app.nlu.features import normalize

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_files(folder, checksums):
    for name, expected in checksums.items():
        with (folder / name).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"File differs from manifest: {name}")


def single_sentence_inputs(tokens, descriptors):
    """Build graph inputs for a batch of independent, single-segment sentences."""
    inputs = {}
    for item in descriptors:
        if item.type != "tensor(int64)":
            raise ValueError(f"Unsupported ONNX input: {item.name} ({item.type})")
        if item.name == "token_type_ids" and item.name not in tokens:
            # This script never tokenizes sentence pairs. All tokens belong to segment 0.
            inputs[item.name] = np.zeros_like(tokens["input_ids"], dtype=np.int64)
        elif item.name in tokens:
            inputs[item.name] = np.asarray(tokens[item.name], dtype=np.int64)
        else:
            raise ValueError(f"Missing ONNX input: {item.name}")
    return inputs


def mean_pool_l2(hidden, attention_mask):
    if hidden.ndim != 3 or hidden.shape[:2] != attention_mask.shape:
        raise ValueError("Token embeddings and attention mask do not match")
    if not np.isfinite(hidden).all():
        raise ValueError("Token embeddings must be finite")
    if not np.isin(attention_mask, [0, 1]).all():
        raise ValueError("Attention mask must contain only zero or one")
    mask = attention_mask[..., None].astype(np.float32)
    counts = mask.sum(axis=1)
    if (counts == 0).any():
        raise ValueError("Each sentence must have at least one valid token")
    pooled = (hidden * mask).sum(axis=1) / counts
    norms = np.linalg.norm(pooled, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms == 0).any():
        raise ValueError("Cannot normalize the pooled sentence vectors")
    return (pooled / norms).astype(np.float32)


def encode_onnx(texts, tokenizer, session, max_length):
    """Encode single-segment sentences with an existing local ONNX session."""
    tokens = tokenizer(
        [normalize(text) for text in texts],
        padding=True,
        truncation=True,
        max_length=max_length,
        return_tensors="np",
    )
    inputs = single_sentence_inputs(tokens, session.get_inputs())
    hidden = session.run(["last_hidden_state"], inputs)[0]
    return mean_pool_l2(hidden, tokens["attention_mask"])


def main():
    # Imports stay inside main so pooling tests do not load either inference engine.
    import onnxruntime as ort
    from transformers import AutoTokenizer

    config = read_json(ROOT / "app/ml/encoder-config.json")
    base = ROOT / "artifacts/releases/encoders" / config["revision"]
    folder = base / "onnx"
    reference = base / "samples"
    manifest = read_json(reference / "manifest.json")
    onnx_manifest = read_json(folder / "manifest.json")
    if manifest["encoder_config"] != config or manifest["backend"] != "pytorch":
        raise ValueError("PyTorch samples do not match the encoder configuration")
    if onnx_manifest["backend"] != "onnx" or any(
        onnx_manifest[key] != value for key, value in config.items()
    ):
        raise ValueError("ONNX files do not match the encoder configuration")
    check_files(reference, manifest["files_sha256"])
    check_files(folder, onnx_manifest["files_sha256"])

    pooling = read_json(folder / "1_Pooling/config.json")
    enabled_modes = {
        key
        for key, value in pooling.items()
        if key.startswith("pooling_mode_") and value
    }
    if enabled_modes != {"pooling_mode_mean_tokens"}:
        raise ValueError("This comparison supports mean pooling only")

    samples = read_json(reference / "sample_texts.json")["samples"]
    if manifest["row_ids"] != [sample["id"] for sample in samples]:
        raise ValueError("Sample order differs from the reference manifest")
    expected = np.load(reference / "sample_vectors.npy", allow_pickle=False)
    if expected.shape != (len(samples), config["embedding_dimension"]):
        raise ValueError("Unexpected reference shape")
    if not np.isfinite(expected).all() or not np.allclose(
        np.linalg.norm(expected, axis=1), 1, atol=1e-4, rtol=0
    ):
        raise ValueError("Reference vectors must be finite and L2-normalized")

    tokenizer = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)
    session = ort.InferenceSession(
        str(folder / "onnx/model.onnx"), providers=["CPUExecutionProvider"]
    )
    output_names = [output.name for output in session.get_outputs()]
    if "last_hidden_state" not in output_names:
        raise ValueError(f"Expected token output last_hidden_state, got {output_names}")
    actual = encode_onnx(
        [sample["text"] for sample in samples],
        tokenizer,
        session,
        config["max_sequence_length"],
    )
    if actual.shape != expected.shape:
        raise ValueError("ONNX sentence vector shape differs from PyTorch")

    cosines = np.sum(actual * expected, axis=1)
    tolerance = manifest["comparison_tolerance"]
    matched = bool(np.allclose(actual, expected, **tolerance))
    report = {
        "encoder_config": config,
        "scope": "six_interface_samples_only",
        "reference_backend": "pytorch",
        "candidate_backend": "onnxruntime",
        "providers": session.get_providers(),
        "packages": {
            name: version(name) for name in ("onnxruntime", "transformers", "numpy")
        },
        "row_ids": manifest["row_ids"],
        "shape": list(actual.shape),
        "dtype": str(actual.dtype),
        "l2_norms": np.linalg.norm(actual, axis=1).tolist(),
        "cosines": cosines.tolist(),
        "min_cosine": float(cosines.min()),
        "median_cosine": float(np.median(cosines)),
        "max_absolute_error": float(np.max(np.abs(actual - expected))),
        "comparison_tolerance": tolerance,
        "vectors_match": matched,
    }
    report_path = base / "samples_onnx_comparison.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Shape: {actual.shape}; dtype: {actual.dtype}")
    print(f"Minimum cosine: {report['min_cosine']:.9f}")
    print(f"Maximum absolute error: {report['max_absolute_error']:.9g}")
    print(f"Vectors match: {matched}")
    print(f"Report saved to: {report_path}")
    if not matched:
        raise SystemExit(
            "Vector comparison failed. Inspect the report before proceeding."
        )


if __name__ == "__main__":
    main()
