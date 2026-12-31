"""Publish a checked reviewed FAQ bundle transactionally. Does not activate models."""

import argparse
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import database
from app.local import configure
from training.eval_faq import DEMO
from training.release_faq import FrozenRun, digest, reviewed


def prepare(folder, review, drafts):
    source = (review / "source.json").read_bytes()
    validation = (review / "validation.json").read_bytes()
    audit = json.loads((review / "review.json").read_bytes())
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if (
        audit["drafts_sha256"] != digest(drafts)
        or audit["sha256"]["source.json"] != digest(source)
        or audit["sha256"]["validation.json"] != digest(validation)
        or manifest["corpus_sha256"] != digest(source)
        or manifest["validation_sha256"] != digest(validation)
        or manifest["version"] != audit["version"]
        or manifest["version"] != folder.name
        or manifest["facility"] != audit["facility"]
        or manifest["at"] != audit["at"]
    ):
        raise ValueError("Review snapshot and frozen bundle differ")
    rows, _, _ = reviewed(source, validation, manifest["facility"], manifest["at"])
    FrozenRun(folder, rows, manifest)
    origins = {r["id"]: r for r in json.loads(drafts)}
    if {r.faq_code for r in rows} != origins.keys():
        raise ValueError("FAQ source IDs differ")
    return rows, origins


def publish(engine, rows, origins):
    added = unchanged = 0
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(73108912)"))
        for row in rows:
            expected = row.model_dump()
            old = (
                conn.execute(
                    text("""
                SELECT e.faq_code, v.version_id, v.facility_code, v.question, v.answer,
                       v.source_ref, v.status, v.approved_by, v.approved_at, v.valid_from, v.valid_to
                FROM faq_versions v JOIN faq_entries e USING(faq_id)
                WHERE v.version_id=:id
            """),
                    {"id": row.version_id},
                )
                .mappings()
                .one_or_none()
            )
            if old:
                if dict(old) != expected:
                    raise ValueError(
                        "Published FAQ version differs. Create a successor."
                    )
                unchanged += 1
                continue
            # Keep existing draft and approved history. Overlapping approved
            # validity periods are rejected by the database constraint.
            entry = conn.execute(
                text("""
                INSERT INTO faq_entries(faq_code,group_code) VALUES (:code,:group)
                ON CONFLICT(faq_code) DO UPDATE SET faq_code=EXCLUDED.faq_code RETURNING faq_id
            """),
                {
                    "code": row.faq_code,
                    "group": origins[row.faq_code].get("group") or "unclassified_draft",
                },
            ).scalar_one()
            number = conn.scalar(
                text(
                    "SELECT coalesce(max(version_no),0)+1 FROM faq_versions WHERE faq_id=:id"
                ),
                {"id": entry},
            )
            conn.execute(
                text("""
                INSERT INTO faq_versions
                (version_id,faq_id,version_no,facility_code,question,answer,source_ref,
                 draft_source,status,approved_by,approved_at,valid_from,valid_to)
                VALUES (:version_id,:entry,:number,:facility_code,:question,:answer,:source_ref,
                        :origin,:status,:approved_by,:approved_at,:valid_from,:valid_to)
            """),
                {
                    **expected,
                    "entry": entry,
                    "number": number,
                    "origin": origins[row.faq_code]["draft_source"],
                },
            )
            added += 1
    return {"inserted": added, "unchanged": unchanged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True, help="Frozen FAQ bundle")
    parser.add_argument(
        "--review", type=Path, required=True, help="Exported review snapshot"
    )
    parser.add_argument("--drafts", type=Path, default=DEMO / "drafts.json")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    rows, origins = prepare(args.folder, args.review, args.drafts.read_bytes())
    if not args.apply:
        print(json.dumps({"checked": len(rows), "dry_run": True}))
        return
    configure()
    engine = database()
    try:
        print(json.dumps(publish(engine, rows, origins)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, SQLAlchemyError) as exc:
        raise SystemExit(
            f"FAQ publication failed ({type(exc).__name__}). Check review, bundle and database constraints."
        ) from None
