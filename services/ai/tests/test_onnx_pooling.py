from types import SimpleNamespace

import numpy as np
import pytest

from training.compare_encoder_samples import mean_pool_l2, single_sentence_inputs


def test_padding_is_excluded_from_mean():
    hidden = np.array([[[2, 0], [0, 2], [100, -100]]], dtype=np.float32)
    actual = mean_pool_l2(hidden, np.array([[1, 1, 0]]))

    np.testing.assert_allclose(actual, [[2**-0.5, 2**-0.5]], atol=1e-6)
    assert actual.dtype == np.float32


@pytest.mark.parametrize(
    ("hidden", "mask"),
    [
        (np.ones((1, 2, 3)), np.ones((1, 3))),
        (np.ones((1, 2, 3)), np.zeros((1, 2))),
        (np.ones((1, 2, 3)), np.array([[1, 2]])),
        (np.zeros((1, 2, 3)), np.ones((1, 2))),
        (np.full((1, 2, 3), np.nan), np.ones((1, 2))),
        (np.full((1, 2, 3), np.inf), np.ones((1, 2))),
    ],
)
def test_invalid_pooling_inputs_are_rejected(hidden, mask):
    with pytest.raises(ValueError):
        mean_pool_l2(hidden, mask)


def test_missing_token_types_default_to_single_segment():
    tokens = {
        "input_ids": np.array([[5, 7, 0], [5, 8, 9]], dtype=np.int32),
        "attention_mask": np.array([[1, 1, 0], [1, 1, 1]]),
    }
    descriptors = [
        SimpleNamespace(name=name, type="tensor(int64)")
        for name in ("input_ids", "attention_mask", "token_type_ids")
    ]

    result = single_sentence_inputs(tokens, descriptors)

    np.testing.assert_array_equal(result["token_type_ids"], np.zeros((2, 3)))
    np.testing.assert_array_equal(result["input_ids"], tokens["input_ids"])
    np.testing.assert_array_equal(result["attention_mask"], tokens["attention_mask"])
    assert all(value.dtype == np.int64 for value in result.values())
    assert "token_type_ids" not in tokens


def test_existing_token_types_are_preserved():
    tokens = {"token_type_ids": np.array([[0, 1]], dtype=np.int64)}
    descriptors = [SimpleNamespace(name="token_type_ids", type="tensor(int64)")]

    result = single_sentence_inputs(tokens, descriptors)

    np.testing.assert_array_equal(result["token_type_ids"], tokens["token_type_ids"])


@pytest.mark.parametrize(
    ("name", "dtype", "message"),
    [
        ("position_ids", "tensor(int64)", "Missing ONNX input"),
        ("input_ids", "tensor(float)", "Unsupported ONNX input"),
    ],
)
def test_unsupported_graph_inputs_are_rejected(name, dtype, message):
    descriptor = SimpleNamespace(name=name, type=dtype)
    with pytest.raises(ValueError, match=message):
        single_sentence_inputs({"input_ids": np.array([[1]])}, [descriptor])
