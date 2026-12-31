import json

import pytest
from sqlalchemy import text

from training.import_faq_drafts import import_drafts, records


def source(code="F1", **changes):
    return {
        "id": code,
        "question": "Câu hỏi?",
        "draft_answer": "Trả lời.",
        "source": "README.md",
        "draft_source": "ai_draft_fixture",
        "status": "needs_review",
        **changes,
    }


def test_missing_metadata_is_explicit_and_provenance_is_preserved():
    row = records(json.dumps([source()]).encode())[0]
    assert row["missing"] == ["facility", "valid_from"]
    assert row["facility"] == "DRAFT_UNASSIGNED"
    assert row["valid_from"].year == 1970
    assert row["source"] == "project:README.md"
    with pytest.raises(ValueError):
        records(json.dumps([source(status="approved")]).encode())


def test_import_is_atomic_repeatable_and_never_approves(isolated_db):
    from alembic.config import Config

    from alembic import command

    migrated = isolated_db
    with migrated.begin() as conn:
        cfg = Config("alembic.ini")
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    raw = json.dumps([source(), source("F2")]).encode()
    rows = records(raw)
    assert import_drafts(migrated, rows) == {"inserted": 2, "unchanged": 0}
    assert import_drafts(migrated, rows) == {"inserted": 0, "unchanged": 2}
    with migrated.connect() as conn:
        assert conn.execute(
            text(
                "SELECT count(*), count(approved_at), count(approved_by), min(status) FROM faq_versions"
            )
        ).one() == (2, 0, 0, "DRAFT")
    # Roll back a new insert if a later existing FAQ has conflicting content.
    changed = records(
        json.dumps([source("F3"), source(draft_answer="Nội dung khác")]).encode()
    )
    with pytest.raises(ValueError, match="Existing FAQ differs"):
        import_drafts(migrated, changed)
    with migrated.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM faq_entries")) == 2
