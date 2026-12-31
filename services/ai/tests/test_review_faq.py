"""Reviewed export and transactional publication, using generated fixtures only."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import numpy as np
import pytest
from sqlalchemy import text

from app.ml import encoder
from app.retrieval.decision import FAQSearch
from app.retrieval.source import FAQSource
from training import calibrate_faq, publish_faq, release_faq, review_faq
from training.import_faq_drafts import import_drafts, records

NOW = datetime(2027, 1, 1, tzinfo=UTC)


def dump(value):
    return json.dumps(value, ensure_ascii=False).encode()


@pytest.fixture
def sheets():
    drafts, original, faq, validation = [], [], [], []
    reviewed = {
        "decision": "APPROVED",
        "reviewer_name": "Fixture Reviewer",
        "reviewed_at": "2026-12-30T00:00:00Z",
    }
    for i in range(48):
        drafts.append(
            {
                "id": f"F{i}",
                "question": f"FAQ {i}?",
                "draft_answer": f"Answer {i}",
                "source": "fixture",
                "draft_source": "ai_draft_fixture",
                "status": "needs_review",
            }
        )
        faq.append(
            {
                "faq_code": f"F{i}",
                "question": f"FAQ {i}?",
                "proposed_answer": f"Answer {i}",
                "source_ref": "simulated:fixture",
                "draft_source": "ai_draft_fixture",
                "facility_code": "FIXTURE",
                "valid_from": "2026-12-31T00:00:00Z",
                "valid_to": "",
                **reviewed,
            }
        )
    for i in range(60):
        row = {
            "id": f"V{i}",
            "query": f"Where is item {i}?",
            "kind": "answerable"
            if i < 48
            else "ambiguous"
            if i < 54
            else "out_of_scope",
            "faq_id": f"F{i}" if i < 48 else "",
            "candidate_ids": "F0|F1" if 48 <= i < 54 else "",
            "source": "fixture",
        }
        original.append({**row, "status": "needs_review"})
        validation.append({**row, **reviewed})
    return (
        faq,
        validation,
        dump(drafts),
        dump(original),
        {"Fixture Reviewer": str(uuid4())},
    )


def test_pending_review_cannot_export_or_create_files(sheets, tmp_path):
    faq, validation = sheets[:2]
    for row in faq + validation:
        row["decision"] = "PENDING"
    assert len(review_faq.inspect(*sheets, NOW)) == 108
    with pytest.raises(ValueError, match="Review incomplete"):
        review_faq.export(tmp_path / "export", "faq1", *sheets, NOW)
    assert not (tmp_path / "export").exists()


@pytest.mark.parametrize(
    "change",
    [
        {"facility_code": "DRAFT_UNASSIGNED"},
        {"valid_from": "1970-01-01T00:00:00Z"},
        {"reviewed_at": "2028-01-01T00:00:00Z"},
        {"reviewed_at": "2026-12-30"},
        {"valid_to": "2026-01-01T00:00:00Z"},
        {"reviewer_name": "Unknown reviewer"},
    ],
)
def test_invalid_review_metadata_is_reported(sheets, change):
    sheets[0][0].update(change)
    assert review_faq.inspect(*sheets, NOW)


def test_export_preserves_content_review_and_identity_and_never_overwrites(
    sheets, tmp_path
):
    folder = review_faq.export(tmp_path / "export", "faq1", *sheets, NOW)
    source = json.loads((folder / "source.json").read_bytes())
    assert len(source) == 48
    assert {r["approved_by"] for r in source} == set(sheets[-1].values())
    assert source[0]["question"] == sheets[0][0]["question"]
    assert all(r["status"] == "APPROVED" for r in source)
    cases = json.loads((folder / "validation.json").read_bytes())
    assert len(cases) == 60 and {r["status"] for r in cases} == {"approved"}
    assert (
        len(json.loads((folder / "review.json").read_bytes())["validation_reviews"])
        == 60
    )
    with pytest.raises(FileExistsError):
        review_faq.export(folder, "faq1", *sheets, NOW)


def test_export_checks_labels_and_provenance(sheets, tmp_path):
    sheets[1][0]["faq_id"] = "UNKNOWN"
    with pytest.raises(ValueError):
        review_faq.export(tmp_path / "bad", "faq1", *sheets, NOW)
    assert not (tmp_path / "bad").exists()
    sheets[1][0]["faq_id"] = "F0"
    sheets[0][0]["draft_source"] = "different"
    with pytest.raises(ValueError, match="provenance"):
        review_faq.export(tmp_path / "bad", "faq1", *sheets, NOW)


@pytest.fixture
def checked_bundle(sheets, tmp_path, monkeypatch):
    def encode(texts):
        result = np.zeros((len(texts), 384), dtype=np.float32)
        for vector, query in zip(result, texts, strict=True):
            numbers = "".join(c if c.isdigit() else " " for c in query).split()
            vector[int(numbers[0]) if numbers else 0] = 1
        return result

    monkeypatch.setattr(encoder, "encode", encode)
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [8] * len(texts))
    monkeypatch.setattr(calibrate_faq, "local_onnx", lambda: encode)
    review = review_faq.export(tmp_path / "review", "faq1", *sheets, NOW)
    folder = release_faq.build(
        tmp_path / "releases",
        "faq1",
        (review / "source.json").read_bytes(),
        (review / "validation.json").read_bytes(),
        "FIXTURE",
        NOW.isoformat(),
    )
    return folder, review, sheets[2]


def test_publication_rejects_changed_snapshot_before_database_access(checked_bundle):
    folder, review, drafts = checked_bundle
    publish_faq.prepare(folder, review, drafts)
    path = review / "source.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="differ"):
        publish_faq.prepare(folder, review, drafts)


def test_publication_preserves_drafts_is_repeatable_and_atomic(
    checked_bundle, isolated_db
):
    from alembic.config import Config

    from alembic import command

    with isolated_db.begin() as conn:
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    folder, review, drafts = checked_bundle
    rows, origins = publish_faq.prepare(folder, review, drafts)
    import_drafts(isolated_db, records(drafts))
    assert publish_faq.publish(isolated_db, rows, origins) == {
        "inserted": 48,
        "unchanged": 0,
    }
    assert publish_faq.publish(isolated_db, rows, origins) == {
        "inserted": 0,
        "unchanged": 48,
    }
    manifest = json.loads((folder / "manifest.json").read_bytes())
    frozen = release_faq.FrozenRun(folder, rows, manifest)
    method = manifest["candidate"]
    search = FAQSearch(frozen.indexes[method], frozen.profiles[method])
    answer = search.ask(
        "Where is item 0?",
        facility="FIXTURE",
        at=NOW,
        current=FAQSource(isolated_db).snapshot("FIXTURE"),
    )
    assert answer.status == "ANSWER" and answer.answer.faq_code == "F0"
    with isolated_db.connect() as conn:
        assert (
            conn.scalar(text("SELECT count(*) FROM faq_versions WHERE status='DRAFT'"))
            == 48
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM faq_versions WHERE status='APPROVED'")
            )
            == 48
        )
        assert (
            conn.scalar(text("SELECT count(*) FROM model_versions WHERE active")) == 0
        )
    new = rows[0].model_copy(update={"faq_code": "NEW", "version_id": uuid4()})
    conflict = rows[0].model_copy(update={"answer": "Changed after publication"})
    with pytest.raises(ValueError, match="differs"):
        publish_faq.publish(
            isolated_db, [new, conflict], {**origins, "NEW": origins["F0"]}
        )
    with isolated_db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM faq_entries")) == 48
