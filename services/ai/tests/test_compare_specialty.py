from uuid import uuid4

import numpy as np
import pytest

from app.nlu.departments import NAMES
from training.compare_specialty import evaluate, select, tune
from training.prepare_specialty import checked_parts
from training.specialty_feedback import ReviewedPhrase, from_reviews, load_reviews


def test_four_methods_keep_test_out_of_tuning_and_reuse_embeddings():
    parts = checked_parts()
    batches = []

    def encode(texts):
        batches.append(len(texts))
        return np.eye(384)[np.arange(len(texts)) % 9]

    models, dev = tune(parts["train"], parts["validation"], encode, "test")
    assert batches == [756, 108]
    assert [len(dev[k]["trials"]) for k in ("S1", "S2", "S3")] == [8, 3, 5]
    assert models["S3"]["labels"] == sorted(NAMES)
    result = evaluate(models, parts["test"], encode, "test")
    assert batches == [756, 108, 216]
    for key in ("S0", "S1", "S2", "S3", "S3_before_threshold", "combined"):
        row = result[key]
        assert row["correct"] + row["wrong"] + row["asked"] == 216
        assert row["test_groups"] == 54
    with pytest.raises(ValueError, match="Overlapping"):
        tune(parts["train"], parts["validation"] + [parts["train"][0]], encode, "test")


def test_extra_errors_cannot_win_by_asking_less():
    good = {"correct": 30, "wrong": 1, "macro_f1": 0.6}
    risky = {"correct": 36, "wrong": 2, "macro_f1": 0.7}
    base = {"C": 1, "validation": good, "cv": good}
    assert select([base, {"C": 4, "validation": risky, "cv": good}]) is base
    assert select([base, {"C": 4, "validation": good, "cv": risky}]) is base


def test_only_latest_approved_rewrites_with_consent_and_new_families():
    parts = checked_parts()
    sample = ReviewedPhrase(
        review_id=uuid4(),
        group_id="FB-eye",
        department_code="MAT",
        deidentified=True,
        service_label_verified=True,
        text="xin khám thị giác ở cơ sở này",
    )
    row = {
        "review_id": sample.review_id,
        "decision": "APPROVED",
        "consent_to_review": True,
        "consent_to_train": True,
        "utterance": "câu gốc riêng tư",
    }
    assert from_reviews([sample], [row], parts) == [(sample.text, "MAT", "FB-eye")]
    for override in (
        {"review_id": uuid4()},
        {"consent_to_train": False},
        {"decision": "REJECTED"},
        {"consent_to_review": False},
        {"utterance": parts["test"][0][0]},
    ):
        with pytest.raises(ValueError):
            from_reviews([sample], [row | override], parts)
    for change in (
        {"text": "Số điện thoại 0987654321"},
        {"text": parts["validation"][0][0]},
        {"group_id": parts["test"][0][2]},
        {"department_code": "UNKNOWN"},
    ):
        with pytest.raises(ValueError):
            from_reviews([sample.model_copy(update=change)], [row], parts)


def test_invalid_review_does_not_echo_raw_input(tmp_path):
    path = tmp_path / "feedback.json"
    path.write_text('[{"text":"private data"}]', encoding="utf8")
    with pytest.raises(ValueError) as exc:
        load_reviews(path, checked_parts())
    assert "private data" not in str(exc.value)
