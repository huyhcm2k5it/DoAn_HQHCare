import sys
from types import ModuleType

import joblib
import numpy as np
import pytest
from sklearn.svm import LinearSVC

from app.nlu.accents import RestoreAccents
from app.nlu.features import IntentTooLong, minilm_features
from app.nlu.intent import IntentModel, predict_intent
from app.nlu.intent_context import intent_context, tagged_intent_context
from app.nlu.scoring import classify
from app.retrieval.minilm import EncoderSpec
from training.prepare import LABELS
from training.train_intent import build_model


@pytest.fixture
def encoder(monkeypatch):
    module = ModuleType("app.ml.encoder")
    module.token_lengths = lambda texts: [8] * len(texts)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return module


def test_over_budget_after_context_does_not_predict_or_train(encoder):
    limit = EncoderSpec.local().max_sequence_length
    encoder.token_lengths = lambda texts: [
        limit + 1 if "chi phí" in t else limit for t in texts
    ]
    encoder.encode = lambda texts: np.eye(len(texts), 384, dtype=np.float32)
    pipeline = build_model("M3").fit(["mẫu 1", "mẫu 2"], LABELS[:2])
    result = predict_intent("hỏi giá", IntentModel("M3", pipeline, 0.0))
    assert result.ask_again and result.intent is None and result.score == 0.0
    with pytest.raises(IntentTooLong):
        pipeline.fit(["mẫu 1", "hỏi giá"], LABELS[:2])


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
    encoded = [
        "khám chuyên khoa",
        "chủ đề: điều chỉnh. đổi lịch",
        "chủ đề: chi phí. hỏi giá",
    ]
    encoder.encode = lambda texts: vectors[[encoded.index(t) for t in texts]]
    features = build_model("M3")["features"]
    train = features.fit_transform(samples)
    path = tmp_path / "features.joblib"
    joblib.dump(features, path)
    query = joblib.load(path).transform(["DOI LICH"])
    centered = vectors[1] - vectors.mean(axis=0)
    np.testing.assert_allclose(query[0], centered / np.linalg.norm(centered), atol=1e-6)
    np.testing.assert_allclose(query[0], train[1], atol=1e-6)


def test_context_preserves_operators_and_order_without_changing_slots():
    original = [
        "không quá 300k, sau 17h30 ngày 21/5",
        "giá khám mắt bao nhiêu tiền",
        "đổi giờ, giữ giá cũ",
        "chào bạn",
        "khoa mắt ở đâu?",
    ]
    assert intent_context(original) == [
        "không quá mức tiền, sau giờ ngày. chi phí, thời gian",
        "giá khám chuyên khoa bao nhiêu tiền. chi phí",
        "đổi giờ, giữ giá cũ. chi phí, thời gian, điều chỉnh",
        "chào bạn",
        "chuyên khoa ở đâu? vị trí, chuyên khoa",
    ]
    assert tagged_intent_context(original) == [
        "chủ đề: chi phí, thời gian. không quá mức tiền, sau giờ ngày",
        "chủ đề: chi phí. giá khám chuyên khoa bao nhiêu tiền",
        "chủ đề: chi phí, thời gian, điều chỉnh. đổi giờ, giữ giá cũ",
        "chào bạn",
        "chủ đề: vị trí, chuyên khoa. chuyên khoa ở đâu?",
    ]
    assert original[0] == "không quá 300k, sau 17h30 ngày 21/5"


def test_only_new_m3_limits_confidence_by_positive_evidence(monkeypatch):
    # Same raw labels and margins for the old pipeline and the new one.
    scores = np.array([[-0.2, -1.2], [0.1, -1.0], [0.8, 0.6], [0.6, 0.6]])
    for classifier, expected in [
        (LinearSVC(), [1.0, 1.1, 0.2, 0.0]),
        (build_model("M3")["classifier"], [0.0, 0.1, 0.2, 0.0]),
    ]:
        classifier.classes_ = np.array(["A", "B"])
        monkeypatch.setattr(classifier, "decision_function", lambda _: scores)
        labels, margins = classify(classifier, np.zeros((4, 384)))
        assert labels.tolist() == ["A"] * 4
        np.testing.assert_allclose(margins, expected)
