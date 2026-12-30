"""Verify exclusion semantics on PostgreSQL without installing an extension."""

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from alembic import command


def test_no_extension_keeps_approved_faq_exclusion(isolated_db, monkeypatch):
    cfg = Config("alembic.ini")
    rev = ScriptDirectory.from_config(cfg).get_revision("002_content").module
    monkeypatch.setattr(rev, "_can_use_btree_gist", lambda: False)
    with isolated_db.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "003_models")
        with Operations.context(MigrationContext.configure(conn)):
            rev.upgrade()
            conn.exec_driver_sql("""
                INSERT INTO faq_entries(faq_code,group_code)
                VALUES ('f1','desk'),('f2','desk')
            """)

            def add(code, number, site, start, end=None):
                conn.execute(
                    text("""
                    INSERT INTO faq_versions(
                        faq_id,version_no,facility_code,question,answer,source_ref,
                        draft_source,status,approved_by,approved_at,valid_from,valid_to
                    )
                    SELECT faq_id,:num,:site,'q','a','simulated:test','test',
                        'APPROVED',gen_random_uuid(),now(),:start,:end
                    FROM faq_entries WHERE faq_code=:code
                """),
                    {
                        "num": number,
                        "site": site,
                        "start": start,
                        "end": end,
                        "code": code,
                    },
                )

            add("f1", 1, "A", "2026-01-01", "2026-02-01")
            add("f1", 2, "A", "2026-02-01")
            add("f1", 3, "B", "2026-01-01")
            add("f2", 1, "A", "2026-01-01")
            with pytest.raises(IntegrityError) as err, conn.begin_nested():
                add("f1", 4, "A", "2026-01-15")
            assert err.value.orig.sqlstate == "23P01"
            rev.downgrade()
            assert conn.exec_driver_sql(
                "SELECT to_regtype('hqh_faq_uuid_range') IS NULL AND "
                "to_regtype('hqh_facility_range') IS NULL"
            ).scalar_one()
            rev.upgrade()
