"""Export local reference vectors for the shared encoder interface."""

import hashlib
import json
from importlib.metadata import version

import numpy as np

from app.ml.encoder import CONFIG_PATH, ROOT, encode
from app.nlu.features import normalize


def write_json(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    source = json.loads(
        (ROOT / "data/encoder_samples.json").read_text(encoding="utf-8")
    )
    samples = source["samples"]
    identifiers = [sample["id"] for sample in samples]
    if not samples or len(set(identifiers)) != len(identifiers):
        raise ValueError("Samples must be nonempty and have unique IDs")

    vectors = encode([sample["text"] for sample in samples])
    destination = ROOT / "artifacts/releases/encoders" / config["revision"] / "samples"
    destination.mkdir(parents=True, exist_ok=True)

    write_json(
        destination / "sample_texts.json",
        {
            **source,
            "samples": [
                {**sample, "normalized_text": normalize(sample["text"])}
                for sample in samples
            ],
        },
    )
    np.save(destination / "sample_vectors.npy", vectors, allow_pickle=False)

    checksums = {}
    for name in ("sample_texts.json", "sample_vectors.npy"):
        with (destination / name).open("rb") as stream:
            checksums[name] = hashlib.file_digest(stream, "sha256").hexdigest()

    write_json(
        destination / "manifest.json",
        {
            "encoder_config": config,
            "backend": "pytorch",
            "row_ids": identifiers,
            "shape": list(vectors.shape),
            "dtype": str(vectors.dtype),
            "comparison_tolerance": {"atol": 1e-5, "rtol": 1e-4},
            "packages": {
                name: version(name)
                for name in ("sentence-transformers", "torch", "numpy", "transformers")
            },
            "files_sha256": checksums,
        },
    )
    print(f"Samples exported to: {destination}")
    print(f"Shape: {vectors.shape}; dtype: {vectors.dtype}")
    print(f"L2 norms: {np.linalg.norm(vectors, axis=1)}")


if __name__ == "__main__":
    main()
