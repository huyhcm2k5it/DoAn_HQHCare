"""Operator tools for reviewed FAQ bundles. Never infer approval from draft CSVs."""

import argparse
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import database
from app.retrieval.faq import FAQVersion, Text
from app.retrieval.source import FAQSource


class ApprovedItem(FAQVersion):
    status: Literal["APPROVED"]
    version_no: int = Field(strict=True, gt=0)
    group_code: Text
    draft_source: Text
    source_ref: str = Field(pattern=r"^(project|simulated):\S")


def ordered(items: list[ApprovedItem]):
    if not items:
        raise ValueError("Empty FAQ bundle")
    keys, ids, groups = set(), set(), {}
    for pos, item in enumerate(items, 1):
        key = item.faq_code, item.version_no
        if (
            key in keys
            or item.version_id in ids
            or groups.setdefault(item.faq_code, item.group_code) != item.group_code
        ):
            raise ValueError(f"FAQ conflict at item {pos} ({item.faq_code})")
        keys.add(key)
        ids.add(item.version_id)
    # Lock topics in a stable order across simultaneous imports.
    batch = sorted(
        enumerate(items, 1),
        key=lambda pair: (pair[1].faq_code, pair[1].facility_code, pair[1].valid_from),
    )
    # A bundle describing multiple periods must be unambiguous even on replay.
    for (_, first), (pos, second) in pairwise(batch):
        if (
            first.faq_code == second.faq_code
            and first.facility_code == second.facility_code
            and (first.valid_to is None or first.valid_to > second.valid_from)
        ):
            raise ValueError(f"FAQ overlap at item {pos} ({second.faq_code})")
    return batch


def predecessor(item: ApprovedItem, versions: list[dict], now: datetime) -> UUID | None:
    """Only an earlier, currently valid open period may be shortened."""
    close = None
    for version in versions:
        if (
            version["status"] != "APPROVED"
            or version["facility_code"] != item.facility_code
        ):
            continue
        start, end = version["valid_from"], version["valid_to"]
        if end is not None and end <= item.valid_from:
            continue
        if item.valid_to is not None and item.valid_to <= start:
            continue
        if (
            end is not None
            or start >= item.valid_from
            or start > now
            or item.valid_from < now
            or version["version_no"] >= item.version_no
            or close is not None
        ):
            raise ValueError("Conflicting FAQ schedule")
        close = version["version_id"]
    return close


def _insert(conn, item: ApprovedItem) -> bool:
    params = item.model_dump()
    conn.execute(
        text("""
        INSERT INTO faq_entries (faq_code, group_code) VALUES (:faq_code, :group_code)
        ON CONFLICT (faq_code) DO NOTHING
    """),
        params,
    )
    entry = (
        conn.execute(
            text("""
        SELECT faq_id, group_code FROM faq_entries WHERE faq_code=:faq_code FOR UPDATE
    """),
            params,
        )
        .mappings()
        .one()
    )
    if entry["group_code"] != item.group_code:
        raise ValueError("Topic mismatch")
    params["faq_id"] = entry["faq_id"]
    versions = (
        conn.execute(
            text("""
        SELECT * FROM faq_versions WHERE faq_id=:faq_id ORDER BY version_no FOR UPDATE
    """),
            params,
        )
        .mappings()
        .all()
    )
    for row in versions:
        if row["version_no"] == item.version_no:
            if any(
                row[k] != v
                for k, v in params.items()
                if k not in ("faq_code", "group_code")
            ):
                raise ValueError("Existing version differs")
            return False
    now = conn.scalar(text("SELECT clock_timestamp()"))
    if item.approved_at > now:
        raise ValueError("Approval has not occurred")
    close = predecessor(item, versions, now)
    if close:
        conn.execute(
            text("""
            UPDATE faq_versions SET valid_to=:end WHERE version_id=:id
        """),
            {"id": close, "end": item.valid_from},
        )
    conn.execute(
        text("""
        INSERT INTO faq_versions (version_id, faq_id, version_no, facility_code,
            question, answer, source_ref, draft_source, status, approved_by, approved_at,
            valid_from, valid_to)
        VALUES (:version_id, :faq_id, :version_no, :facility_code, :question, :answer,
            :source_ref, :draft_source, :status, :approved_by, :approved_at, :valid_from, :valid_to)
    """),
        params,
    )
    return True


def import_approved(engine: Engine, items: list[ApprovedItem]) -> int:
    batch = ordered(items)
    inserted = 0
    with engine.begin() as conn:
        for pos, item in batch:
            try:
                inserted += int(_insert(conn, item))
            except (SQLAlchemyError, ValueError) as exc:
                raise ValueError(
                    f"FAQ import failed at item {pos} ({item.faq_code})"
                ) from exc
    return inserted


def revoke(engine: Engine, version_id: UUID) -> datetime:
    with engine.begin() as conn:
        conn.execute(
            text("""
            SELECT e.faq_id FROM faq_entries e JOIN faq_versions v ON e.faq_id=v.faq_id
            WHERE v.version_id=:id FOR UPDATE OF e
        """),
            {"id": version_id},
        )
        start = conn.scalar(
            text("""
            UPDATE faq_versions SET status='REVOKED'
            WHERE version_id=:id AND status='APPROVED' RETURNING valid_from
        """),
            {"id": version_id},
        )
        if start is None:
            raise ValueError("Expected an approved version")
        return start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("import-approved").add_argument(
        "--source", required=True, type=Path
    )
    withdraw = commands.add_parser("revoke")
    withdraw.add_argument("--version", required=True, type=UUID)
    withdraw.add_argument(
        "--confirm-gap",
        action="store_true",
        required=True,
        help="Previous expiry stays unchanged. Confirm a possible gap in coverage.",
    )
    export = commands.add_parser("snapshot")
    export.add_argument("--facility", required=True)
    export.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    engine = database()
    try:
        if args.command == "import-approved":
            items = TypeAdapter(list[ApprovedItem]).validate_json(
                args.source.read_bytes()
            )
            print(f"Inserted {import_approved(engine, items)} versions")
        elif args.command == "revoke":
            start = revoke(engine, args.version)
            print(
                f"Previous expiry unchanged. Check coverage from {start.isoformat()}."
            )
        else:
            rows = FAQSource(engine).snapshot(args.facility)
            if not rows:
                parser.error("No approved FAQ versions at this facility")
            with args.output.open("xb") as stream:
                stream.write(
                    TypeAdapter(tuple[FAQVersion, ...]).dump_json(rows, indent=2)
                )
    except (OSError, SQLAlchemyError, ValueError) as exc:
        if type(exc) is ValueError and str(exc).startswith("FAQ "):
            parser.error(str(exc))
        parser.error("Check database access, approval, input bundle and destination.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
