"""Run the real PostgreSQL constraints on dedicated local or Neon test databases."""

import os
import re
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import MagicMock
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient

from alembic import command
from app.db.feedback import FeedbackStore
from app.db.sessions import ChatError
from app.main import create_app
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25Index, FAQVersion
from app.retrieval.source import FAQSource
from app.schemas import Feedback, Intent
from app.settings import Settings
from training.manage_faq import (
    ApprovedItem,
    import_approved,
    ordered,
    predecessor,
    revoke,
)

CONTENT = {
    "faq_entries",
    "faq_versions",
    "faq_variants",
    "chat_feedback",
    "feedback_reviews",
}


def test_content_revision_and_postgres_ddl():
    scripts = ScriptDirectory.from_config(Config("alembic.ini"))
    rev = scripts.get_revision("002_content")
    assert rev.down_revision == "003_models"
    assert len(scripts.get_heads()) == 1
    assert rev.revision in {r.revision for r in scripts.walk_revisions()}

    def render(operation):
        output = StringIO()
        ctx = MigrationContext.configure(
            dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}
        )
        with Operations.context(ctx):
            operation()
        return output.getvalue()

    upgrade = render(rev.module.upgrade)
    downgrade = render(rev.module.downgrade)
    created = re.findall(r"CREATE TABLE (\w+)", upgrade)
    assert set(created) == CONTENT
    assert re.findall(r"DROP TABLE (\w+)", downgrade) == created[::-1]
    assert "DROP EXTENSION" not in downgrade
    assert "INSERT INTO" not in upgrade
    labels = upgrade.split("corrected_intent IN (")[1].split(")")[0]
    assert set(re.findall(r"'([A-Z_]+)'", labels)) == {i.value for i in Intent}


test_db = urlsplit(os.getenv("AI_TEST_DATABASE_URL", ""))
postgres_test = pytest.mark.skipif(
    not (
        (test_db.hostname or "").endswith(".neon.tech")
        or (
            test_db.hostname == "127.0.0.1"
            and test_db.path == "/hqh_ai_test"
            and not test_db.query
        )
    ),
    reason="Requires a dedicated Neon test database or local hqh_ai_test",
)


def migrate(conn, revision):
    cfg = Config("alembic.ini")
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, revision)
    return cfg


def approved_item(number, **changes):
    now = datetime.now(UTC)
    return ApprovedItem.model_validate(
        {
            "faq_code": f"F{number:02d}",
            "group_code": "desk",
            "facility_code": "A",
            "version_id": uuid4(),
            "version_no": 1,
            "draft_source": "fixture",
            "question": "Quầy nào?",
            "answer": "Quầy A.",
            "source_ref": "simulated:test",
            "status": "APPROVED",
            "approved_by": uuid4(),
            "approved_at": now - timedelta(days=2),
            "valid_from": now - timedelta(days=1),
        }
        | changes
    )


def test_faq_preflight_blocks_invalid_approval_and_overlap_before_database():
    engine = MagicMock()
    first = approved_item(1)
    with pytest.raises(ValueError):
        approved_item(1, status="DRAFT")
    with pytest.raises(ValueError):
        approved_item(1, approved_by=None)
    with pytest.raises(ValueError, match="item 2"):
        import_approved(engine, [first, approved_item(1)])
    with pytest.raises(ValueError, match="overlap"):
        import_approved(engine, [first, approved_item(1, version_no=2)])
    engine.begin.assert_not_called()
    second = approved_item(1, version_no=2, valid_from=datetime.now(UTC))
    closed = first.model_copy(update={"valid_to": second.valid_from})
    assert ordered([second, closed]) == [(2, closed), (1, second)]


def test_only_open_current_period_can_be_shortened():
    now = datetime.now(UTC)
    day = timedelta(days=1)
    current = approved_item(1).model_dump()
    future = approved_item(1, version_no=2, valid_from=now + 2 * day)
    assert predecessor(future, [current], now) == current["version_id"]
    for changes in (
        {"valid_to": now + day},
        {"status": "REVOKED"},
        {"facility_code": "B"},
    ):
        assert predecessor(future, [current | changes], now) is None
    for changes in (
        {"valid_from": now + day},
        {"valid_to": now + 3 * day},
        {"version_no": 3},
    ):
        with pytest.raises(ValueError, match="schedule"):
            predecessor(future, [current | changes], now)


def test_source_never_reuses_a_snapshot_after_failure():
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    row = approved_item(1).model_dump(
        exclude={"group_code", "version_no", "draft_source"}
    )
    conn.execute.return_value.mappings.return_value = [row]
    source = FAQSource(engine)
    assert source.snapshot("A")[0].version_id == row["version_id"]
    assert conn.execute.call_args.args[1] == {"facility": "A"}
    conn.execute.side_effect = sa.exc.SQLAlchemyError("secret")
    with pytest.raises(ConnectionError, match="source unavailable") as failure:
        source.snapshot("A")
    assert "secret" not in str(failure.value)


def test_health_rejects_missing_or_stale_faq_source(monkeypatch):
    row = FAQVersion.model_validate(
        approved_item(1).model_dump(
            exclude={"group_code", "version_no", "draft_source"}
        )
    )
    index = BM25Index.build("v1", [row])
    search = FAQSearch(
        index, Thresholds(method="bm25", faq_version="v1", min_score=0.2, min_gap=0.1)
    )
    source = FAQSource(MagicMock())
    snapshot = MagicMock(return_value=[row])
    monkeypatch.setattr(FAQSource, "snapshot", snapshot)
    assert not source.ready(search, "A", "v2")
    app = create_app(
        Settings(faq_version="", rules_version=""),
        readiness=lambda: source.ready(search, "A", "v1"),
    )
    with TestClient(app) as client:
        assert client.get("/ai/health").status_code == 200
        for invalid in ([], [row.model_copy(update={"answer": "changed"})]):
            snapshot.return_value = invalid
            response = client.get("/ai/health")
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "AI_NOT_READY"
        snapshot.side_effect = ConnectionError
        assert client.get("/ai/health").status_code == 503


@postgres_test
def test_import_rollback_replay_and_withdrawal(isolated_db):
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
    source = FAQSource(isolated_db)
    batch = [approved_item(i) for i in range(1, 49)]
    assert import_approved(isolated_db, batch[-1:]) == 1
    bad = batch[:-1] + [batch[-1].model_copy(update={"answer": "Changed"})]
    with pytest.raises(ValueError, match="item 48"):
        import_approved(isolated_db, bad)
    assert [row.faq_code for row in source.snapshot("A")] == ["F48"]
    assert import_approved(isolated_db, batch) == 47
    assert import_approved(isolated_db, batch) == 0
    boundary = datetime.now(UTC) + timedelta(days=1)
    new = approved_item(1, version_no=2, valid_from=boundary)
    assert import_approved(isolated_db, [new]) == 1
    assert import_approved(isolated_db, [new]) == 0
    old, next_version = source.snapshot("A")[:2]
    assert old.valid_to == boundary
    assert not old.eligible("A", boundary) and next_version.eligible("A", boundary)
    assert revoke(isolated_db, new.version_id) == boundary
    assert source.snapshot("A")[0].valid_to == boundary
    with pytest.raises(ValueError):
        import_approved(isolated_db, [new])
    assert len(source.snapshot("A")) == 48


@postgres_test
def test_feedback_repository_permissions_and_revisions(isolated_db):
    owner, reviewer, mid = uuid4(), uuid4(), uuid4()
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
        sid = conn.scalar(
            sa.text("""
            INSERT INTO chat_sessions (session_id, owner_id, expires_at)
            VALUES (gen_random_uuid(), :owner, now() + interval '1 hour') RETURNING session_id
        """),
            {"owner": owner},
        )
        conn.execute(
            sa.text("""
            INSERT INTO chat_messages
                (message_id,session_id,request_id,context_version,request,response)
            VALUES (:mid,:sid,gen_random_uuid(),1,'{"text": "test"}','{"intent": "ASK_LOCATION"}')
        """),
            {"mid": mid, "sid": sid},
        )
    store = FeedbackStore(isolated_db)
    body = Feedback(
        message_id=mid,
        rating="NOT_HELPFUL",
        consent_to_review=True,
        consent_to_train=True,
    )
    with pytest.raises(ChatError) as denied:
        store.record(uuid4(), body)
    assert denied.value.status == 404
    store.record(owner, body)
    store.record(owner, body)
    assert not store.current(for_training=True)
    (entry,) = store.current()
    fid = entry["feedback_id"]
    assert entry["predicted"] == "ASK_LOCATION"
    store.review(
        fid, reviewer, approve=True, reason="checked", corrected=Intent.ASK_PROCEDURE
    )
    assert store.current(for_training=True)[0]["corrected_intent"] == "ASK_PROCEDURE"
    store.review(fid, reviewer, approve=False, reason="duplicate")
    assert not store.current(for_training=True)
    store.review(fid, reviewer, approve=True, reason="checked again")
    store.record(owner, body.model_copy(update={"consent_to_train": False}))
    assert not store.current(for_training=True)
    with pytest.raises(ValueError, match="superseded"):
        store.review(fid, reviewer, approve=True, reason="old")
    store.record(
        owner, Feedback(message_id=mid, rating="HELPFUL", consent_to_review=False)
    )
    assert not store.current()
    with isolated_db.connect() as conn:
        assert conn.scalar(sa.text("SELECT count(*) FROM chat_feedback")) == 3


@contextmanager
def rejected(conn, *states, constraint=None):
    # Roll back just the failed statement, so subsequent assertions still run.
    with pytest.raises(sa.exc.IntegrityError) as exc, conn.begin_nested():
        yield
    assert exc.value.orig.sqlstate in (states or ("23514",))
    if constraint:
        assert exc.value.orig.diag.constraint_name == constraint


@postgres_test
def test_round_trip_preserves_chat_and_models(isolated_db):
    with isolated_db.begin() as conn:
        cfg = migrate(conn, "003_models")
        before = set(sa.inspect(conn).get_table_names())
        assert len(before - {"alembic_version"}) == 9
        session = conn.exec_driver_sql("""
            INSERT INTO chat_sessions (session_id, owner_id, expires_at)
            VALUES (gen_random_uuid(), gen_random_uuid(), now() + interval '1 hour')
            RETURNING session_id
        """).scalar_one()
        conn.exec_driver_sql("""
            INSERT INTO dataset_versions (version, dataset_sha256, split_sha256)
            VALUES ('test', repeat('a', 64), repeat('b', 64))
        """)
        command.upgrade(cfg, "002_content")
        assert set(sa.inspect(conn).get_table_names()) == before | CONTENT
        extension = "SELECT oid FROM pg_extension WHERE extname = 'btree_gist'"
        oid = conn.exec_driver_sql(extension).scalar_one_or_none()
        if oid is None:
            assert (
                conn.exec_driver_sql(
                    "SELECT to_regtype('hqh_faq_uuid_range')"
                ).scalar_one()
                is not None
            )
        command.downgrade(cfg, "003_models")
        assert set(sa.inspect(conn).get_table_names()) == before
        assert conn.exec_driver_sql(extension).scalar_one_or_none() == oid
        assert (
            conn.exec_driver_sql("SELECT to_regtype('hqh_faq_uuid_range')").scalar_one()
            is None
        )
        command.upgrade(cfg, "002_content")
        assert set(sa.inspect(conn).get_table_names()) == before | CONTENT
        assert conn.scalar(sa.text("SELECT session_id FROM chat_sessions")) == session
        assert conn.scalar(sa.text("SELECT version FROM dataset_versions")) == "test"
        assert conn.scalar(sa.text("SELECT count(*) FROM faq_entries")) == 0


def add_version(conn, faq, number, site="A", start="2027-01-01 00:00+07", end=None):
    return conn.scalar(
        sa.text("""
            INSERT INTO faq_versions
                (faq_id, version_no, facility_code, question, answer, source_ref,
                 draft_source, valid_from, valid_to)
            VALUES (:faq, :n, :site, 'Where?', 'Lobby', 'simulated:MP-02',
                    'fixture', :start, :end)
            RETURNING version_id
        """),
        {"faq": faq, "n": number, "site": site, "start": start, "end": end},
    )


def approve(conn, version):
    conn.execute(
        sa.text("""
            UPDATE faq_versions SET status='APPROVED',
                approved_by=gen_random_uuid(), approved_at=now()
            WHERE version_id=:v
        """),
        {"v": version},
    )


@postgres_test
def test_periods_and_revocation(isolated_db):
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
        faq = conn.exec_driver_sql("""
            INSERT INTO faq_entries (faq_code, group_code)
            VALUES ('F1','location') RETURNING faq_id
        """).scalar_one()
        cutoff = "2027-05-21 09:00+07"
        old = add_version(conn, faq, 1, end=cutoff)
        approve(conn, old)
        new = add_version(conn, faq, 2, start=cutoff)
        approve(conn, new)
        approve(conn, add_version(conn, faq, 3, site="B"))
        overlapping = add_version(conn, faq, 4)
        with rejected(conn, "23P01"):
            approve(conn, overlapping)
        with rejected(conn):
            conn.execute(
                sa.text(
                    "UPDATE faq_versions SET status='APPROVED' WHERE version_id=:v"
                ),
                {"v": overlapping},
            )
        with rejected(conn):
            add_version(conn, faq, 5, start=cutoff, end=cutoff)
        with rejected(conn):
            add_version(conn, faq, 0)
        with rejected(conn, "23505"):
            add_version(conn, faq, 1, site="B")
        with rejected(conn, "23503"):
            add_version(conn, uuid4(), 1)

        def active(at):
            return conn.execute(
                sa.text("""
                    SELECT version_id FROM faq_versions
                    WHERE faq_id=:faq AND status='APPROVED' AND facility_code='A'
                    AND tstzrange(valid_from, valid_to, '[)') @> CAST(:at AS timestamptz)
                """),
                {"faq": faq, "at": at},
            ).scalar_one_or_none()

        assert active("2027-05-21 08:59:59+07") == old
        assert active(cutoff) == new
        assert active("2027-05-21 09:00:01+07") == new
        conn.execute(
            sa.text("UPDATE faq_versions SET status='REVOKED' WHERE version_id=:v"),
            {"v": new},
        )
        assert active(cutoff) is None
        approve(conn, add_version(conn, faq, 5, start=cutoff))


@postgres_test
def test_competing_approvals_cannot_both_commit(isolated_db):
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
        faq = conn.exec_driver_sql("""
            INSERT INTO faq_entries (faq_code, group_code)
            VALUES ('F1','location') RETURNING faq_id
        """).scalar_one()
        first, second = (add_version(conn, faq, n) for n in (1, 2))

    with isolated_db.begin() as writer:
        approve(writer, first)
        # The first transaction still holds an uncommitted overlapping period.
        with pytest.raises(sa.exc.DBAPIError) as blocked, isolated_db.begin() as other:
            other.exec_driver_sql("SET LOCAL lock_timeout = '500ms'")
            approve(other, second)
        assert blocked.value.orig.sqlstate == "55P03"

    with isolated_db.begin() as conn:
        with rejected(conn, "23P01"):
            approve(conn, second)
        assert (
            conn.exec_driver_sql("""
            SELECT version_id FROM faq_versions WHERE status='APPROVED'
        """).scalar_one()
            == first
        )


@postgres_test
def test_variant_belongs_to_one_version(isolated_db):
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
        entry = sa.text("""
            INSERT INTO faq_entries (faq_code, group_code)
            VALUES ('F1', 'location') RETURNING faq_id
        """)
        faq = conn.scalar(entry)
        with rejected(conn, "23505"):
            conn.scalar(entry)
        first, second = (add_version(conn, faq, n) for n in (1, 2))
        variant = sa.text("""
            INSERT INTO faq_variants (version_id, variant_text) VALUES (:v, :text)
        """)
        for version in (first, second):
            conn.execute(variant, {"v": version, "text": "Reception?"})
        with rejected(conn, "23505"):
            conn.execute(variant, {"v": first, "text": "Reception?"})
        with rejected(conn):
            conn.execute(variant, {"v": first, "text": "  \t "})
        # PostgreSQL may report RESTRICT (23001) or the FK violation (23503).
        # Both deletes must be blocked by the actual parent-child constraint.
        with rejected(
            conn, "23001", "23503", constraint="faq_variants_version_id_fkey"
        ):
            conn.execute(
                sa.text("DELETE FROM faq_versions WHERE version_id=:v"), {"v": first}
            )
        with rejected(conn, "23001", "23503", constraint="faq_versions_faq_id_fkey"):
            conn.exec_driver_sql("DELETE FROM faq_entries")


@postgres_test
def test_feedback_consent_history_and_deletion(isolated_db):
    with isolated_db.begin() as conn:
        migrate(conn, "002_content")
        session = conn.exec_driver_sql("""
            INSERT INTO chat_sessions (session_id, owner_id, created_at, expires_at)
            VALUES (gen_random_uuid(), gen_random_uuid(), now() - interval '2 hours',
                    now() + interval '1 hour') RETURNING session_id
        """).scalar_one()
        first, second = conn.scalars(
            sa.text("""
                INSERT INTO chat_messages
                    (message_id, session_id, request_id, context_version, request, response)
                SELECT gen_random_uuid(), :sid, gen_random_uuid(), n, '{}', '{}'
                FROM generate_series(1, 2) AS n RETURNING message_id
            """),
            {"sid": session},
        )
        feedback = sa.text("""
            INSERT INTO chat_feedback
                (message_id, revision, rating, correction, consent_to_review, consent_to_train)
            VALUES (:message, :n, :rating, :text, :review, :train)
            RETURNING feedback_id
        """)
        values = {
            "message": first,
            "n": 1,
            "rating": "NOT_HELPFUL",
            "text": None,
            "review": False,
            "train": False,
        }
        for invalid in (
            {"text": "Correction"},
            {"train": True},
            {"n": 0},
            {"rating": "OTHER"},
            {"review": True, "text": "  "},
            {"review": True, "text": "A" * 501},
        ):
            with rejected(conn):
                conn.scalar(feedback, values | invalid)
        allowed = values | {"review": True, "train": True, "text": "Đ" * 500}
        f1 = conn.scalar(feedback, allowed)
        f2 = conn.scalar(feedback, allowed | {"message": second})
        with rejected(conn, "23505"):
            conn.scalar(feedback, values)
        review = sa.text("""
            INSERT INTO feedback_reviews
                (feedback_id, review_no, reviewer_id, decision, reason, corrected_intent)
            VALUES (:id, :n, gen_random_uuid(), :decision, 'Reviewed', :intent)
        """)
        row = {"id": f1, "n": 1, "decision": "APPROVED", "intent": "ASK_LOCATION"}
        for invalid in (
            {"n": 0},
            {"decision": "OTHER"},
            {"intent": "NOT_AN_INTENT"},
        ):
            with rejected(conn):
                conn.execute(review, row | invalid)
        conn.execute(review, row)
        with rejected(conn, "23505"):
            conn.execute(review, row)
        conn.execute(review, row | {"id": f2, "decision": "REJECTED"})
        conn.execute(review, row | {"id": f2, "n": 2})
        # Select the latest revision before checking permissions, even if
        # the previous revision was approved for training.
        eligible = sa.text("""
            WITH latest AS (
                SELECT DISTINCT ON (message_id) * FROM chat_feedback
                ORDER BY message_id, revision DESC
            )
            SELECT message_id FROM latest f WHERE consent_to_review AND consent_to_train
            AND (SELECT decision FROM feedback_reviews r WHERE r.feedback_id=f.feedback_id
                 ORDER BY review_no DESC LIMIT 1) = 'APPROVED'
        """)
        assert set(conn.scalars(eligible)) == {first, second}
        conn.scalar(feedback, values | {"n": 2})
        assert list(conn.scalars(eligible)) == [second]

        def counts():
            return conn.exec_driver_sql("""
                SELECT (SELECT count(*) FROM chat_feedback),
                       (SELECT count(*) FROM feedback_reviews)
            """).one()

        conn.exec_driver_sql(
            "UPDATE chat_sessions SET expires_at=now() - interval '1 hour'"
        )
        assert counts() == (3, 3)
        conn.execute(
            sa.text("DELETE FROM chat_messages WHERE message_id=:m"), {"m": first}
        )
        assert counts() == (1, 2)
        assert list(conn.scalars(eligible)) == [second]
        conn.exec_driver_sql("DELETE FROM chat_sessions")
        assert counts() == (0, 0)
