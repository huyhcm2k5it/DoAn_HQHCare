"""Import only FAQ source content as DRAFT. Never read validation or test queries."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import database
from app.local import configure
from training.eval_faq import DEMO, draft_corpus


def records(raw: bytes):
    draft_corpus(raw)
    rows = json.loads(raw)
    result = []
    for row in rows:
        missing = [k for k in ("facility", "valid_from") if not row.get(k)]
        result.append(
            {
                "code": row["id"],
                "group": row.get("group") or "unclassified_draft",
                "facility": row.get("facility") or "DRAFT_UNASSIGNED",
                "question": row["question"],
                "answer": row["draft_answer"],
                "source": (row.get("source_type") or "project") + ":" + row["source"],
                "origin": row["draft_source"],
                # Draft-only placeholder, not an approval or clinical effective date.
                "valid_from": datetime.fromisoformat(
                    row.get("valid_from") or "1970-01-01T00:00:00+00:00"
                ),
                "valid_to": datetime.fromisoformat(row["valid_to"])
                if row.get("valid_to")
                else None,
                "missing": missing,
            }
        )
    return result


def import_drafts(engine, rows):
    added = existing = 0
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(73108912)"))
        for row in rows:
            payload = {k: v for k, v in row.items() if k != "missing"}
            previous = (
                conn.execute(
                    text("""
                SELECT v.facility_code, v.question, v.answer, v.source_ref, v.draft_source,
                       v.valid_from, v.valid_to
                FROM faq_entries e JOIN faq_versions v USING (faq_id)
                WHERE e.faq_code=:code
            """),
                    payload,
                )
                .mappings()
                .all()
            )
            wanted = (
                row["facility"],
                row["question"],
                row["answer"],
                row["source"],
                row["origin"],
                row["valid_from"],
                row["valid_to"],
            )
            if previous:
                if not any(tuple(p.values()) == wanted for p in previous):
                    raise ValueError(
                        "Existing FAQ differs. Review before adding a successor."
                    )
                existing += 1
                continue
            entry = conn.execute(
                text("""
                INSERT INTO faq_entries(faq_code,group_code) VALUES (:code,:group)
                ON CONFLICT (faq_code) DO UPDATE SET faq_code=EXCLUDED.faq_code RETURNING faq_id
            """),
                payload,
            ).scalar_one()
            payload["entry"] = entry
            payload["vid"] = uuid5(NAMESPACE_URL, "hqh:faq-draft:" + row["code"])
            conn.execute(
                text("""
                INSERT INTO faq_versions
                (version_id,faq_id,version_no,facility_code,question,answer,source_ref,draft_source,status,valid_from,valid_to)
                VALUES (:vid,:entry,1,:facility,:question,:answer,:source,:origin,'DRAFT',:valid_from,:valid_to)
            """),
                payload,
            )
            added += 1
    return {"inserted": added, "unchanged": existing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEMO / "drafts.json")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    rows = records(raw)
    audit = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "rows": len(rows),
        "missing_metadata": {r["code"]: r["missing"] for r in rows if r["missing"]},
        "placeholder_facility": "DRAFT_UNASSIGNED",
        "placeholder_valid_from": "1970-01-01T00:00:00Z",
        "status": "DRAFT",
        "checked_at": datetime.now(UTC).isoformat(),
    }
    if args.apply:
        configure()
        engine = database()
        try:
            audit.update(import_drafts(engine, rows))
        finally:
            engine.dispose()
    else:
        audit["dry_run"] = True
    dest = DEMO / "neon-draft-import.json"
    dest.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(json.dumps({k: v for k, v in audit.items() if k != "missing_metadata"}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, SQLAlchemyError) as exc:
        # Drivers can include connection details or SQL parameters in errors.
        raise SystemExit(
            f"Draft import failed ({type(exc).__name__}). No partial transaction committed."
        ) from None
