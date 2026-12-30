"""Optional, training-only cache for trusted local MiniLM feature batches."""

import hashlib
import json
import os
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from app.ml import encoder
from app.nlu import features
from training.prepare import digest


def fingerprint():
    config = json.loads(encoder.CONFIG_PATH.read_bytes())
    root = Path(os.environ.get("AI_RELEASE_DIR", encoder.ROOT / "artifacts/releases"))
    manifest = root / "encoders" / config["revision"] / "pytorch/manifest.json"
    return {
        "config": config,
        "weights_manifest": digest(manifest),
        "encoder": digest(Path(encoder.__file__)),
        "features": digest(Path(features.__file__)),
        "versions": {
            package: version(package)
            for package in (
                "torch",
                "transformers",
                "sentence-transformers",
                "tokenizers",
            )
        },
    }


def cached_batch(directory, signature, texts):
    payload = json.dumps([signature, texts], sort_keys=True).encode()
    key = hashlib.sha256(payload).hexdigest()
    path = directory / (key + ".npz")
    if path.exists():
        with np.load(path, allow_pickle=False) as data:
            values = data["vectors"]
            if (
                values.dtype != np.float32
                or values.shape != (len(texts), 384)
                or not np.isfinite(values).all()
                or not np.allclose(np.linalg.norm(values, axis=1), 1, atol=1e-4)
                or data["checksum"].item()
                != hashlib.sha256(values.tobytes()).hexdigest()
            ):
                raise ValueError("Invalid cached MiniLM vectors")
            return values
    values = features.minilm_features(texts)
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=directory, delete=False) as output:
        np.savez(
            output,
            vectors=values,
            checksum=hashlib.sha256(values.tobytes()).hexdigest(),
        )
    Path(output.name).replace(path)
    return values


def matrices(features, texts, targets, queries, directory):
    # Only replace the stateless transformation on this new, private pipeline.
    # Restore it before copying or serializing the fitted model.
    signature = fingerprint()
    transformer = features["minilm"]
    original = transformer.func
    try:
        transformer.func = lambda batch: cached_batch(directory, signature, batch)
        return features.fit_transform(texts, targets), features.transform(queries)
    finally:
        transformer.func = original
