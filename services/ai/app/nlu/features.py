"""Text transformations shared by the fitted pipelines and inference."""

import unicodedata

import numpy as np


def normalize(text: str) -> str:
    """Keep accents, price operators, negation, abbreviations and intentional typos."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def fold_accents(text: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if not unicodedata.combining(char)
    ).replace("đ", "d")


class IntentTooLong(ValueError):
    """Truncating the message could discard a constraint or negation."""


def minilm_features(texts: list[str]) -> np.ndarray:
    """Only the shared encoder owns MiniLM. Never pickle its weights in a classifier."""
    try:
        from app.ml.encoder import encode, token_lengths
    except ModuleNotFoundError as exc:
        if exc.name != "app.ml.encoder":
            raise
        raise ValueError(
            "M3 requires Hưng's app/ml/encoder.py with encode(texts)"
        ) from exc

    from app.retrieval.minilm import EncoderSpec

    inputs = [normalize(text) for text in texts]
    limit = EncoderSpec.local().max_sequence_length
    if any(length > limit for length in token_lengths(inputs)):
        raise IntentTooLong(f"Prepared M3 input exceeds {limit} tokens")
    vectors = np.asarray(encode(inputs), dtype=np.float32)
    if vectors.shape != (len(texts), 384) or not np.isfinite(vectors).all():
        raise ValueError("Expected one finite 384-dimensional vector per utterance")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4):
        raise ValueError("Expected L2-normalized MiniLM vectors")
    return vectors
