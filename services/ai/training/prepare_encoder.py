"""Download the pinned MiniLM model for local CPU inference."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "app/ml/encoder-config.json"

COMMON_FILES = [
    "config.json",
    "config_sentence_transformers.json",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "sentencepiece.bpe.model",
    "1_Pooling/config.json",
]
BACKEND_FILES = {
    "pytorch": ["model.safetensors"],
    "onnx": ["onnx/model.onnx"],
}


def snapshot_download(**options):
    # Offline tests use a fake downloader without installing the encoder stack.
    from huggingface_hub import snapshot_download as download

    return download(**options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=BACKEND_FILES, default="pytorch")
    args = parser.parse_args(argv)

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    destination = (
        ROOT / "artifacts/releases/encoders" / config["revision"] / args.backend
    )
    files = COMMON_FILES + BACKEND_FILES[args.backend]

    snapshot_download(
        repo_id=config["model_id"],
        revision=config["revision"],
        local_dir=destination,
        allow_patterns=files,
    )

    checksums = {}
    for name in files:
        path = destination / name
        if not path.is_file():
            raise FileNotFoundError(f"Missing model file: {name}")
        with path.open("rb") as stream:
            checksums[name] = hashlib.file_digest(stream, "sha256").hexdigest()

    manifest = {
        **config,
        "backend": args.backend,
        "files_sha256": checksums,
    }
    manifest_path = destination / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Model prepared at: {destination}")


if __name__ == "__main__":
    main()
