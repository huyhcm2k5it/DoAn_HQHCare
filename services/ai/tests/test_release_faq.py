"""Offline end-to-end FAQ packaging. No team queries or database access."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest

from app.bootstrap import load_faq
from app.ml import encoder
from app.retrieval.decision import Thresholds
from app.retrieval.faq import BM25Index, FAQVersion
from app.retrieval.minilm import EncoderSpec
from app.retrieval.scoring import Score
from app.settings import Settings
from training import calibrate_faq, preview_faq, release_faq

NOW = datetime(2027, 1, 1, tzinfo=UTC)


def dump(items):
    return json.dumps(items, ensure_ascii=False).encode()


@pytest.fixture
def inputs():
    source, validation, tests = [], [], []
    for i in range(48):
        version = FAQVersion(
            faq_code=f"F{i}",
            version_id=uuid4(),
            facility_code="A",
            question=f"Mục {i} ở đâu?",
            answer=f"Phòng {i}",
            source_ref="simulated:fixture",
            status="APPROVED",
            approved_by=uuid4(),
            approved_at=NOW,
            valid_from=NOW,
        )
        source.append(version.model_dump(mode="json"))
        for j in (1, 2):
            tests.append(
                {
                    "id": f"T{i}-{j}",
                    "faq_id": f"F{i}",
                    "query": f"Đường tới mục {i} cách {j}",
                    "source": "fixture",
                    "status": "approved",
                }
            )
    for i in range(60):
        validation.append(
            {
                "id": f"V{i}",
                "kind": "answerable"
                if i < 48
                else "ambiguous"
                if i < 54
                else "out_of_scope",
                "faq_id": f"F{i}" if i < 48 else "",
                "candidate_ids": "F0|F1" if 48 <= i < 54 else "",
                "query": f"Tìm mục {i}",
                "source": "fixture",
                "status": "approved",
            }
        )
    return source, validation, tests


@pytest.fixture
def bundle(inputs, monkeypatch, tmp_path):
    def encode(texts):
        matrix = np.zeros((len(texts), 384), dtype=np.float32)
        for row, text in zip(matrix, texts, strict=True):
            idx = next((int(t) for t in text.split() if t.isdecimal()), 0)
            row[idx] = 1.0
        return matrix

    monkeypatch.setattr(encoder, "encode", encode)
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [6] * len(texts))
    monkeypatch.setattr(calibrate_faq, "local_onnx", lambda: encode)
    source, validation, tests = map(dump, inputs)
    folder = release_faq.build(
        tmp_path, "faq1", source, validation, "A", NOW.isoformat()
    )
    test = tmp_path / "test.json"
    test.write_bytes(tests)
    return folder, source, validation, test, tmp_path / "score.json"


def test_build_load_and_measure_three_frozen_indexes(bundle, tmp_path):
    _folder, source, validation, _test, output = bundle
    settings = Settings(
        faq_version="faq1",
        encoder_version=EncoderSpec.local().revision,
        facility_code="A",
    )
    search = load_faq(
        SimpleNamespace(root=tmp_path), settings, SimpleNamespace(name="M1")
    )
    report = release_faq.score(*bundle)
    assert report["candidate"] == search.thresholds.method
    assert report["split"] == "test" and output.exists()
    assert set(report["methods"]) == {"bm25", "minilm", "hybrid"}
    for result in report["methods"].values():
        assert result["metrics"]["answerable"] == 96
        assert result["metrics"]["errors"] == 0
        assert result["metrics"]["recall_at_3"] == 1
    assert "Đường tới" not in output.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        release_faq.score(*bundle)
    with pytest.raises(FileExistsError):
        release_faq.build(tmp_path, "faq1", source, validation, "A", NOW.isoformat())


def test_check_lock_before_reading_test_queries(bundle):
    folder, source, validation, test, output = bundle
    missing = test.with_name("never-open.json")
    with pytest.raises(ValueError, match="inputs changed"):
        release_faq.score(folder, source + b" ", validation, missing, output)
    (folder / "thresholds.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed FAQ artifact"):
        release_faq.score(folder, source, validation, missing, output)
    assert not output.exists()


@pytest.mark.parametrize("problem", ["draft", "wrong_facility", "validation", "future"])
def test_reject_unreviewed_or_incomplete_input(inputs, problem, tmp_path):
    source, validation, _ = inputs
    if problem == "draft":
        source[0]["status"] = "DRAFT"
    elif problem == "wrong_facility":
        source[0]["facility_code"] = "B"
    elif problem == "future":
        source[0]["valid_from"] = "2028-04-05T00:00:00Z"
    else:
        validation[0]["status"] = "needs_review"
    with pytest.raises(ValueError):
        release_faq.build(
            tmp_path, "faq1", dump(source), dump(validation), "A", NOW.isoformat()
        )
    assert not (tmp_path / "faq/faq1").exists()


@pytest.mark.parametrize(
    "problem", ["overlap", "copied", "target", "duplicate", "draft", "missing"]
)
def test_isolate_held_out_questions(inputs, problem):
    source, validation, tests = inputs
    rows, docs, cases = release_faq.reviewed(
        dump(source), dump(validation), "A", NOW.isoformat()
    )
    if problem == "overlap":
        tests[0]["query"] = "TIM MUC 0!"
    elif problem == "copied":
        tests[0]["query"] = source[1]["answer"]
    elif problem == "target":
        tests[0]["faq_id"] = "F3"
    elif problem == "duplicate":
        tests[0]["id"] = tests[2]["id"]
    elif problem == "draft":
        tests[0]["status"] = "needs_review"
    else:
        tests.pop()
    with pytest.raises(ValueError):
        release_faq.test_cases(dump(tests), rows, docs, cases)


def test_hybrid_agreement_is_required_for_answers_only():
    old = Thresholds(
        method="hybrid",
        faq_version="v",
        min_score=0.016,
        min_gap=0.0005,
        min_cosine=0.5,
        rrf_k=60,
    )
    profile = Thresholds(
        **old.model_dump(exclude={"require_agreement"}), require_agreement=True
    )
    single = Score("A", 1 / 61 + 1 / 62, 0.9)
    assert old.candidates((single,)) == [single]
    assert profile.candidates((single,)) == []
    shared = Score("A", 2 / 61, 0.9)
    assert profile.candidates((shared,)) == [shared]
    tied = Score("B", single.score, 0.8)
    assert profile.candidates((single, tied)) == [single, tied]
    assert not profile.candidates((Score("A", 2 / 61, 0.3),))
    with pytest.raises(ValueError, match="Agreement"):
        Thresholds(
            method="bm25",
            faq_version="v",
            min_score=1,
            min_gap=0.5,
            require_agreement=True,
        )


def test_old_bm25_index_retains_its_parameters(inputs):
    row = FAQVersion.model_validate(inputs[0][0])
    new = BM25Index.build("new", [row])
    assert new.b == 0.25
    legacy = new.model_dump(mode="json", exclude={"b"})
    assert BM25Index.load(dump(legacy), expected_version="new").b == 0.75


def test_reject_validation_copy_in_scheduled_answer(inputs):
    source, validation, _ = inputs
    source.append(
        source[0]
        | {
            "faq_code": "NEW",
            "version_id": str(uuid4()),
            "answer": validation[0]["query"],
            "valid_from": "2029-01-01T00:00:00Z",
        }
    )
    with pytest.raises(ValueError, match="overlaps"):
        release_faq.reviewed(dump(source), dump(validation), "A", NOW.isoformat())


def test_preview_keeps_drafts_offline_and_rejects_stale_report(monkeypatch):
    from app.retrieval.faq import BM25_PARAMETERS

    raw = dump(
        [
            {
                "id": "F",
                "question": "Đặt lịch thế nào?",
                "draft_answer": "Chọn giờ khám.",
                "status": "needs_review",
                "source": "simulated",
                "draft_source": "fixture",
            }
        ]
    )
    version = release_faq.digest(raw)
    profile = Thresholds(method="bm25", faq_version=version, min_score=0.1, min_gap=1)
    report = {
        "corpus": "drafts",
        "status": "validation_candidate_only",
        "corpus_sha256": version,
        "bm25": BM25_PARAMETERS,
        "model": EncoderSpec.local().model_dump(),
        "candidate": "bm25",
        "methods": {"bm25": {"trial": profile.model_dump()}},
    }
    monkeypatch.setattr(encoder, "encode", lambda texts: np.zeros((len(texts), 384)))
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [8] * len(texts))
    ask = preview_faq.preview(report, raw)
    assert ask("Đặt lịch") == "[F] Chọn giờ khám."
    assert "Chưa đủ" in ask("Thời tiết")
    with pytest.raises(ValueError, match="hiệu chỉnh"):
        preview_faq.preview(report, raw + b" ")
