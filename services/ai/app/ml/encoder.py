"""Shared CPU MiniLM encoder with one model per process."""

import json
import os
from pathlib import Path
from threading import Lock

import numpy as np

from app.nlu.features import normalize

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "app/ml/encoder-config.json"
DIMENSION = 384

_model = None
_model_lock = Lock()


def _get_model():
    global _model

    with _model_lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer

            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            root = Path(os.environ.get("AI_RELEASE_DIR", ROOT / "artifacts/releases"))
            folder = root / "encoders" / config["revision"] / "pytorch"

            if not folder.is_dir():
                raise FileNotFoundError(
                    "MiniLM is not prepared. Run: python -m training.prepare_encoder"
                )

            model = SentenceTransformer(
                str(folder),
                device="cpu",
                local_files_only=True,
            )

            if model.get_embedding_dimension() != DIMENSION:
                raise ValueError("Expected a 384-dimensional MiniLM model")

            if model.max_seq_length != config["max_sequence_length"]:
                raise ValueError("Model token limit differs from configuration")

            _model = model

        return _model


def token_lengths(texts: list[str]) -> list[int]:
    """Count tokens including special tokens before any MiniLM truncation."""
    if not texts:
        return []
    batch = _get_model().tokenizer(
        [normalize(text) for text in texts],
        add_special_tokens=True,
        truncation=False,
        padding=False,
        # Counting intentionally accepts over-budget input before FAQ splitting.
        verbose=False,
    )
    return [len(ids) for ids in batch["input_ids"]]


def encode(texts: list[str]) -> np.ndarray:
    """Return one finite, L2-normalized float32 vector per input text."""
    if not isinstance(texts, list):
        raise TypeError("texts must be a list of strings")

    if any(not isinstance(text, str) for text in texts):
        raise TypeError("Every input must be a string")

    if not texts:
        return np.empty((0, DIMENSION), dtype=np.float32)

    normalized = [normalize(text) for text in texts]
    if any(not text for text in normalized):
        raise ValueError("Input texts must not be blank")

    vectors = _get_model().encode(
        normalized,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    vectors = np.asarray(vectors, dtype=np.float32)

    if vectors.shape != (len(texts), DIMENSION):
        raise ValueError("Unexpected embedding shape")

    if not np.isfinite(vectors).all():
        raise ValueError("Embeddings contain non-finite values")

    norms = np.linalg.norm(vectors, axis=1)
    if not np.allclose(norms, 1.0, atol=1e-4, rtol=0):
        raise ValueError("Embeddings must be L2-normalized")

    return vectors
