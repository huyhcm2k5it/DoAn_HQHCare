"""Opt-in correctness checks for local ONNX and PyTorch weights."""

import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from app.ml import encoder
from app.nlu.features import normalize
from training.compare_encoder_samples import encode_onnx

pytestmark = pytest.mark.skipif(
    os.getenv("AI_TEST_REAL_ENCODER") != "1",
    reason="Set AI_TEST_REAL_ENCODER=1 after preparing both encoder backends",
)


@pytest.fixture(scope="module")
def runtime():
    import onnxruntime as ort
    from transformers import AutoTokenizer

    config = json.loads(encoder.CONFIG_PATH.read_text(encoding="utf-8"))
    folder = encoder.ROOT / "artifacts/releases/encoders" / config["revision"] / "onnx"
    tokenizer = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)
    session = ort.InferenceSession(
        str(folder / "onnx/model.onnx"), providers=["CPUExecutionProvider"]
    )
    source = json.loads(
        (encoder.ROOT / "data/encoder_samples.json").read_text(encoding="utf-8")
    )
    texts = [sample["text"] for sample in source["samples"]]

    def encode(texts):
        return encode_onnx(texts, tokenizer, session, config["max_sequence_length"])

    return SimpleNamespace(
        encode=encode,
        tokenizer=tokenizer,
        limit=config["max_sequence_length"],
        texts=texts,
        batch=encode(texts),
    )


def test_real_onnx_matches_pytorch(runtime):
    actual = runtime.batch
    assert actual.shape == (len(runtime.texts), 384)
    assert actual.dtype == np.float32
    assert np.isfinite(actual).all()
    np.testing.assert_allclose(np.linalg.norm(actual, axis=1), 1.0, atol=1e-4, rtol=0)
    np.testing.assert_allclose(
        actual, encoder.encode(runtime.texts), atol=1e-5, rtol=1e-4
    )


def test_real_onnx_single_and_batch_agree(runtime):
    singles = np.vstack([runtime.encode([text])[0] for text in runtime.texts])
    np.testing.assert_allclose(singles, runtime.batch, atol=1e-5, rtol=1e-4)


def test_real_onnx_preserves_reversed_order(runtime):
    actual = runtime.encode(list(reversed(runtime.texts)))
    np.testing.assert_allclose(actual, runtime.batch[::-1], atol=1e-5, rtol=1e-4)


def test_real_onnx_truncation_and_padding_match_pytorch(runtime):
    long_text = "Tôi muốn hỏi về thủ tục trước khi đến khám. " * 30
    raw_tokens = runtime.tokenizer(
        normalize(long_text), truncation=False, return_length=True
    )
    assert len(raw_tokens["input_ids"]) > runtime.limit

    texts = ["Khám mắt", long_text]
    tokens = runtime.tokenizer(
        [normalize(text) for text in texts],
        padding=True,
        truncation=True,
        max_length=runtime.limit,
        return_tensors="np",
    )
    assert tokens["input_ids"].shape == (2, runtime.limit)
    assert tokens["attention_mask"][0].sum() < runtime.limit
    assert tokens["attention_mask"][1].sum() == runtime.limit

    actual = runtime.encode(texts)
    expected = encoder.encode(texts)
    np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=1e-4)
    for index, text in enumerate(texts):
        np.testing.assert_allclose(
            runtime.encode([text])[0], actual[index], atol=1e-5, rtol=1e-4
        )
