from pathlib import Path

import joblib
import numpy as np
import pytest

from app.nlu.features import minilm_features
from training import embedding_cache
from training.prepare import LABELS
from training.train_intent import build_model, train


def test_only_reuse_the_same_ordered_batch_and_encoder(tmp_path, monkeypatch):
    calls = []

    def encode(texts):
        calls.append(texts)
        return np.eye(len(texts), 384, dtype=np.float32)

    monkeypatch.setattr(embedding_cache.features, "minilm_features", encode)
    texts = ["hỏi giá", "giờ khám"]
    cache = embedding_cache.cached_batch
    first = cache(tmp_path, "revision-1", texts)
    np.testing.assert_array_equal(cache(tmp_path, "revision-1", texts), first)
    assert len(calls) == 1
    (path,) = tmp_path.glob("*.npz")
    with np.load(path, allow_pickle=False) as data:
        checksum = data["checksum"]
        assert set(data.files) == {"vectors", "checksum"}
    np.savez(path, vectors=first[::-1], checksum=checksum)
    with pytest.raises(ValueError, match="Invalid cached"):
        cache(tmp_path, "revision-1", texts)
    cache(tmp_path, "revision-1", texts[::-1])
    cache(tmp_path, "revision-2", texts)
    assert calls == [texts, texts[::-1], texts]


def test_cache_never_enters_the_served_pipeline(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(embedding_cache, "fingerprint", lambda: "frozen")

    def encode(texts):
        calls.append(len(texts))
        return np.eye(len(texts), 384, dtype=np.float32)

    monkeypatch.setattr(embedding_cache.encoder, "encode", encode)
    monkeypatch.setattr(
        embedding_cache.encoder, "token_lengths", lambda batch: [4] * len(batch)
    )
    for _ in range(2):
        features = build_model("M3")["features"]
        embedding_cache.matrices(
            features, ["giá", "đổi"], LABELS[:2], ["giá"], tmp_path
        )
        joblib.dump(features, tmp_path / "features.joblib")
        loaded = joblib.load(tmp_path / "features.joblib")
        assert loaded["minilm"].func is minilm_features
    assert calls == [2, 1]


def test_cache_is_an_explicit_training_option():
    with pytest.raises(ValueError, match="requires M3"):
        train(Path("unused"), demo=True, tune=True, cache_embeddings=True)
