import sys
from types import ModuleType

import joblib
import numpy as np
import pytest

from app.nlu.accents import RestoreAccents
from app.nlu.features import minilm_features
from training.prepare import LABELS
from training.train_intent import build_model


@pytest.fixture
def encoder(monkeypatch):
    module = ModuleType("app.ml.encoder")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


def test_missing_encoder_only_blocks_m3(monkeypatch):
    monkeypatch.setitem(sys.modules, "app.ml.encoder", None)
    build_model("M2")
    with pytest.raises(ValueError, match="encoder.py"):
        minilm_features(["học phí"])


@pytest.mark.parametrize(
    "vectors",
    [
        np.zeros((2, 384)),
        np.zeros((1, 384)),
        np.ones((2, 383)),
        np.full((2, 384), np.nan),
        np.full((2, 384), np.inf),
        np.ones((2, 384)),
    ],
)
def test_invalid_shared_vectors(encoder, vectors):
    encoder.encode = lambda _: vectors
    with pytest.raises(ValueError):
        minilm_features(["một", "hai"])


def test_m3_preserves_order_and_reuses_encoder_after_reload(encoder, tmp_path):
    # Test double for the interface only. These vectors never enter a benchmark.
    calls = []
    samples = [f"mẫu {i}" for i in range(len(LABELS))]

    def encode(texts):
        calls.append(texts)
        return np.eye(len(samples), 384)[[samples.index(s) for s in texts]]

    encoder.encode = encode
    model = build_model("M3").fit(samples, LABELS)
    path = tmp_path / "M3.joblib"
    joblib.dump(model, path)
    result = joblib.load(path).predict(["  MẪU  3 ", "mẫu 1"])
    assert result.tolist() == [LABELS[3], LABELS[1]]
    assert calls == [samples, ["mẫu 3", "mẫu 1"]]


def test_restore_accents_uses_context_and_refuses_ties():
    restore = RestoreAccents().fit(["tăng giá", "tầng hai", "tang gia"])
    assert restore.transform(["TANG GIA", "tang hai", "tang", "tầng giá"]) == [
        "tăng giá",
        "tầng hai",
        "tang",
        "tầng giá",
    ]


def test_restore_accents_preserves_codes_negation_and_punctuation():
    restore = RestoreAccents().fit(["không quá", "từ giờ", "đổi lịch"])
    assert restore.transform([" KHONG qua 300k,  doi lich tu 17h30 ngay 21/5?"]) == [
        "không quá 300k, đổi lịch từ 17h30 ngay 21/5?"
    ]


def test_restore_accents_never_learns_from_queries_or_old_fit():
    restore = RestoreAccents().fit(["khám mắt"])
    assert restore.transform(["đổi lịch", "doi lich"]) == ["đổi lịch", "doi lich"]
    restore.fit(["đổi lịch"])
    assert restore.transform(["kham mat", "doi lich"]) == ["kham mat", "đổi lịch"]


def test_m3_reuses_training_accents_for_single_query(encoder, tmp_path):
    samples = ["khám mắt", "đổi lịch", "hỏi giá"]
    vectors = np.eye(3, 384, dtype=np.float32)
    encoder.encode = lambda texts: vectors[[samples.index(t) for t in texts]]
    features = build_model("M3")["features"]
    train = features.fit_transform(samples)
    path = tmp_path / "features.joblib"
    joblib.dump(features, path)
    query = joblib.load(path).transform(["DOI LICH"])
    np.testing.assert_array_equal(query[0], vectors[1])
    np.testing.assert_allclose(query[0], train[1], atol=1e-6)
