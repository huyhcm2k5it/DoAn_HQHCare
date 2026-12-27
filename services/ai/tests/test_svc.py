import json

import numpy as np
import pytest

from training.eval_specialty import report
from training.prepare_specialty import checked_parts
from training.train_specialty import fit, predict, vectors


def test_svc_pipeline_with_stub_embeddings():
    data = checked_parts()
    rng = np.random.default_rng(12)

    def encode(texts):
        x = rng.normal(size=(len(texts), 384))
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    model = json.loads(
        json.dumps(fit(data["train"], data["validation"], encode, "stub"))
    )
    result = report(data["test"], model, encode, "stub")
    for metrics in result.values():
        assert np.sum(metrics["confusion_matrix"]) == 216
        assert 0 <= metrics["ask_rate"] <= 1
    with pytest.raises(ValueError):
        predict(model, encode, ["x"], "changed")
    for bad in [np.ones((1, 384)), np.zeros((1, 3)), np.full((1, 384), np.nan)]:
        with pytest.raises(ValueError):
            vectors(lambda _, x=bad: x, ["x"])


def test_both_thresholds_and_group_errors():
    from training.train_specialty import decisions

    scores = np.array([[0.2, 0.0], [0.8, 0.79], [0.8, 0.5], [0.8, 0.8]])
    answers = decisions(scores, ["a", "b"], 0.5, 0.1)
    assert [a.ask_again for a in answers] == [True, True, False, True]
    assert answers[2].code == "a" and answers[2].gap == pytest.approx(0.3)
    data = [("Mắt", "TMH", "group"), ("khoa mắt", "TMH", "group")]
    metrics = report(data)["dictionary"]
    assert metrics["wrong"] == 2 and metrics["wrong_groups"] == 1


def test_no_guess_on_negative_scores_or_malformed_bundle():
    from app.nlu.departments import NAMES
    from training.train_specialty import decisions, validate_model

    assert decisions(np.array([[-0.01, -1.0]]), ["x", "y"], -1.0, 0.1)[0].ask_again
    good = {
        "encoder": "rev",
        "labels": sorted(NAMES),
        "minimum": 0.0,
        "margin": 0.2,
        "weights": np.ones((len(NAMES), 384)).tolist(),
        "bias": [0] * len(NAMES),
    }
    validate_model(good, "rev")
    for override in (
        {"weights": [[1]]},
        {"bias": [float("inf")] * len(NAMES)},
        {"labels": list(reversed(good["labels"]))},
        {"minimum": float("nan")},
        {"margin": -0.1},
        {"encoder": "stale"},
    ):
        with pytest.raises(ValueError):
            validate_model(good | override, "rev")


def test_combined_metrics_keep_a_direct_match_and_count_abstentions(monkeypatch):
    monkeypatch.setattr(
        "training.eval_specialty.predict", lambda *args: ["TIM", "MAT", "?"]
    )
    rows = [
        ("khám mắt", "MAT", "a"),
        ("đo thị lực", "MAT", "b"),
        ("khám khớp", "CXK", "c"),
    ]
    scores = report(rows, model={})
    assert scores["svc"]["wrong"] == 1
    assert scores["dictionary"]["asked"] == 2
    assert scores["combined"]["correct"] == 2
    assert scores["combined"]["asked"] == 1
    assert scores["combined"]["answered_accuracy"] == 1
    assert scores["combined"]["accuracy"] == pytest.approx(2 / 3)
