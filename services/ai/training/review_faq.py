"""Check review worksheets and export a reviewed FAQ snapshot. No database or test access."""

import argparse
import csv
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import AwareDatetime, TypeAdapter

from app.ml.registry import version_id
from app.retrieval.faq import FAQVersion
from training.eval_faq import DEMO, ROOT, Case, draft_corpus, validate

REVIEW = ROOT / "data/faq-review"


def read_sheet(path, key):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    ids = [row.get(key, "") for row in rows]
    if not all(ids) or len(ids) != len(set(ids)) or any(None in row for row in rows):
        raise ValueError("Missing or duplicate worksheet IDs or malformed CSV")
    return rows


def stamp(value):
    return TypeAdapter(AwareDatetime).validate_python(value)


def inspect(faq, validation, drafts, originals, reviewers, at):
    expected = set(draft_corpus(drafts))
    original_rows = TypeAdapter(list[Case]).validate_json(originals)
    if {r["faq_code"] for r in faq} != expected or len(faq) != 48:
        raise ValueError("FAQ worksheet IDs differ from the 48 source FAQs")
    if {r["id"] for r in validation} != {c.id for c in original_rows} or len(
        validation
    ) != 60:
        raise ValueError("Validation worksheet IDs differ from the 60 source cases")
    issues = []
    for kind, rows, key in (("faq", faq, "faq_code"), ("validation", validation, "id")):
        for row in rows:
            fields = []
            if row.get("decision") != "APPROVED":
                fields.append("decision")
            if not row.get("reviewer_name", "").strip():
                fields.append("reviewer_name")
            else:
                try:
                    UUID(reviewers[row["reviewer_name"]])
                except (KeyError, ValueError, TypeError):
                    fields.append("reviewer_uuid")
            try:
                if stamp(row.get("reviewed_at", "")) > at:
                    raise ValueError("Future review")
            except ValueError:
                fields.append("reviewed_at")
            if kind == "faq":
                if (
                    not row.get("facility_code", "").strip()
                    or row["facility_code"] == "DRAFT_UNASSIGNED"
                ):
                    fields.append("facility_code")
                try:
                    start = stamp(row.get("valid_from", ""))
                    if start.year == 1970:
                        raise ValueError("Draft placeholder")
                    if row.get("valid_to") and stamp(row["valid_to"]) <= start:
                        raise ValueError("Invalid interval")
                except ValueError:
                    fields.append("valid_from/valid_to")
                if not re.match(r"^(project|simulated):\S", row.get("source_ref", "")):
                    fields.append("source_ref")
                for name in ("question", "proposed_answer"):
                    if not row.get(name, "").strip():
                        fields.append(name)
            if fields:
                issues.append({"kind": kind, "id": row[key], "fields": fields})
    return issues


def snapshot(version, faq, validation, drafts, originals, reviewers, at):
    facilities = {r["facility_code"] for r in faq}
    if len(facilities) != 1:
        raise ValueError("Export requires one facility shared by all FAQs")
    original_faq = {r["id"]: r for r in json.loads(drafts)}
    original_cases = {r.id: r for r in TypeAdapter(list[Case]).validate_json(originals)}
    versions = []
    for row in faq:
        if row["draft_source"] != original_faq[row["faq_code"]]["draft_source"]:
            raise ValueError("FAQ provenance differs from source")
        versions.append(
            FAQVersion(
                faq_code=row["faq_code"],
                version_id=uuid5(NAMESPACE_URL, f"hqh:faq:{version}:{row['faq_code']}"),
                facility_code=row["facility_code"],
                question=row["question"],
                answer=row["proposed_answer"],
                source_ref=row["source_ref"],
                status="APPROVED",
                approved_by=UUID(reviewers[row["reviewer_name"]]),
                approved_at=stamp(row["reviewed_at"]),
                valid_from=stamp(row["valid_from"]),
                valid_to=stamp(row["valid_to"]) if row.get("valid_to") else None,
            )
        )
    cases = []
    for row in validation:
        if row["source"] != original_cases[row["id"]].source:
            raise ValueError("Validation provenance differs from source")
        cases.append(
            Case(
                **{
                    k: row[k]
                    for k in (
                        "id",
                        "query",
                        "kind",
                        "faq_id",
                        "candidate_ids",
                        "source",
                    )
                },
                status="approved",
            )
        )
    facility = next(iter(facilities))
    active = {
        v.faq_code: (v.question, v.answer) for v in versions if v.eligible(facility, at)
    }
    validate(active, cases)
    return versions, cases, facility


def export(folder, version, faq, validation, drafts, originals, reviewers, at):
    version_id(version)
    if folder.exists():
        raise FileExistsError("Export folder exists. Preserve the previous export.")
    issues = inspect(faq, validation, drafts, originals, reviewers, at)
    if issues:
        raise ValueError(
            f"Review incomplete for {len(issues)} rows. Run check for details."
        )
    versions, cases, facility = snapshot(
        version, faq, validation, drafts, originals, reviewers, at
    )
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp) / "snapshot"
        stage.mkdir()
        payloads = {
            "source.json": [v.model_dump(mode="json") for v in versions],
            "validation.json": [c.model_dump() for c in cases],
        }
        for name, payload in payloads.items():
            (stage / name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf8",
            )
        manifest = {
            "version": version,
            "facility": facility,
            "at": at.isoformat(),
            "drafts_sha256": hashlib.sha256(drafts).hexdigest(),
            "original_validation_sha256": hashlib.sha256(originals).hexdigest(),
            "review_sha256": hashlib.sha256(
                json.dumps(
                    {"faq": faq, "validation": validation, "reviewers": reviewers},
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode()
            ).hexdigest(),
            "sha256": {
                name: hashlib.sha256((stage / name).read_bytes()).hexdigest()
                for name in payloads
            },
            "validation_reviews": {
                r["id"]: {
                    "reviewer_name": r["reviewer_name"],
                    "reviewed_at": r["reviewed_at"],
                }
                for r in validation
            },
        }
        (stage / "review.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
        stage.rename(folder)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "export"))
    parser.add_argument("--faq", type=Path, default=REVIEW / "faq_review.csv")
    parser.add_argument(
        "--validation", type=Path, default=REVIEW / "validation_review.csv"
    )
    parser.add_argument("--drafts", type=Path, default=DEMO / "drafts.json")
    parser.add_argument(
        "--original-validation", type=Path, default=DEMO / "validation.json"
    )
    parser.add_argument(
        "--reviewers",
        type=Path,
        help="JSON mapping reviewer names to real account UUIDs",
    )
    parser.add_argument("--at", default=datetime.now(UTC).isoformat())
    parser.add_argument("--output", type=Path)
    parser.add_argument("--version")
    args = parser.parse_args()
    faq = read_sheet(args.faq, "faq_code")
    validation = read_sheet(args.validation, "id")
    drafts, originals = args.drafts.read_bytes(), args.original_validation.read_bytes()
    reviewers = json.loads(args.reviewers.read_bytes()) if args.reviewers else {}
    at = stamp(args.at)
    if args.action == "check":
        issues = inspect(faq, validation, drafts, originals, reviewers, at)
        if not issues:
            snapshot("review-check", faq, validation, drafts, originals, reviewers, at)
        print(
            json.dumps(
                {
                    "ready": not issues,
                    "faq_rows": len(faq),
                    "validation_rows": len(validation),
                    "issues": issues,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if not args.output or not args.version:
            parser.error("export requires --output and --version")
        print(
            export(
                args.output,
                args.version,
                faq,
                validation,
                drafts,
                originals,
                reviewers,
                at,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(
            f"FAQ review export failed ({type(exc).__name__}): {exc}"
        ) from None
