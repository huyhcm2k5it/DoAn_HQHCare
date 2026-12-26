"""Opt-in integration tests using the prepared local MiniLM weights."""

import os

import numpy as np
import pytest

from app.ml import encoder
from app.nlu.features import minilm_features
from training.train_specialty import vectors as specialty_vectors

pytestmark = pytest.mark.skipif(
    os.getenv("AI_TEST_REAL_ENCODER") != "1",
    reason="Set AI_TEST_REAL_ENCODER=1 after preparing the local MiniLM weights",
)

TEXTS = [
    "  TÔI   MUỐN KHÁM MẮT ",
    "Đi khám lần đầu cần mang theo những giấy tờ gì?",
    "Tôi không muốn khám buổi sáng, chỉ tìm lịch sau 17 giờ dưới 300 nghìn.",
    "kham tim mach bao nhieu tien",
]


@pytest.fixture(scope="module")
def batch_vectors():
    # Missing or invalid weights must fail when these tests are explicitly enabled.
    return encoder.encode(TEXTS)


def test_real_output_contract(batch_vectors):
    assert batch_vectors.shape == (len(TEXTS), 384)
    assert batch_vectors.dtype == np.float32
    assert np.isfinite(batch_vectors).all()
    np.testing.assert_allclose(
        np.linalg.norm(batch_vectors, axis=1), 1.0, atol=1e-4, rtol=0
    )


@pytest.mark.parametrize("caller", ["intent", "specialty"])
def test_real_shared_encoder_callers(batch_vectors, caller):
    model = encoder._get_model()
    if caller == "intent":
        actual = minilm_features(TEXTS)
    else:
        actual = specialty_vectors(encoder.encode, TEXTS)

    np.testing.assert_allclose(actual, batch_vectors, atol=1e-5, rtol=1e-4)
    assert encoder._get_model() is model


def test_real_input_order(batch_vectors):
    order = [3, 0, 2, 1]
    actual = encoder.encode([TEXTS[index] for index in order])

    np.testing.assert_allclose(actual, batch_vectors[order], atol=1e-5, rtol=1e-4)


def test_real_single_and_batch_agree(batch_vectors):
    actual = np.vstack([encoder.encode([text])[0] for text in TEXTS])

    # Different padding lengths can introduce small floating-point differences.
    np.testing.assert_allclose(actual, batch_vectors, atol=1e-5, rtol=1e-4)
