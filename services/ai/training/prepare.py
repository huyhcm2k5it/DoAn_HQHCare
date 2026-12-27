"""Validate, normalize and merge intent contributions without fitting features."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from app.nlu.features import fold_accents, normalize
from app.schemas import Intent

ROOT = Path(__file__).resolve().parents[1]
DEMO_FILES = (ROOT / "data/drafts/huy.csv", ROOT / "data/demo/supplement.csv")
FIELDS = ("id", "text", "intent", "group_id", "source")
LABELS = [item.value for item in Intent]


# Digest of the canonical team manifest, including the approval, the exact
# corpus digest and all original partition IDs and digests. No wildcard sources.
APPROVED_V1_SHA = "0ac85b198db6a901154701abcc57c55901c429dcd7e29478e32770963ecccf10"


def approved_v1(split: dict) -> bool:
    if "approval" not in split and split.get("version") != "intent-v1":
        return False
    encoded = (json.dumps(split, sort_keys=True, indent=2) + "\n").encode("utf8")
    if hashlib.sha256(encoded).hexdigest() != APPROVED_V1_SHA:
        raise ValueError("Invalid intent-v1 approval or changed split")
    return True


def output_dir(demo: bool) -> Path:
    return ROOT / "artifacts" / ("demo" if demo else "team")


def ensure_unlocked(folder: Path) -> None:
    if (folder / "tuned" / "selection.lock.json").exists():
        raise ValueError(
            "Selection locked. Archive this experiment before starting another"
        )


def ensure_new_dataset(folder: Path) -> None:
    """Protect the working copy of an approved dataset from generic rebuilds."""
    ensure_unlocked(folder)
    manifest = folder / "split.json"
    if manifest.exists():
        split = json.loads(manifest.read_bytes())
        if split.get("mode") == "team" and approved_v1(split):
            raise ValueError(
                "Approved intent-v1 is frozen. Archive it before replacing this dataset"
            )


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(FIELDS):
            raise ValueError(f"{path}: expected columns {FIELDS}")
        rows = []
        for row in reader:
            if None in row or any(
                not value or not value.strip() for value in row.values()
            ):
                raise ValueError(f"{path}:{reader.line_num}: missing or extra field")
            rows.append({key: value.strip() for key, value in row.items()})
        return rows


def prepare(
    files: list[Path] | tuple[Path, ...], *, demo: bool, team_split: dict | None = None
) -> list[dict]:
    rows = []
    ids = set()
    groups = {}
    variants = {}
    texts = {}
    approved = team_split is not None and approved_v1(team_split)
    for path in files:
        # A separate H1 file must still pass the usual external-source checks.
        allow_synthetic = demo or (
            approved and digest(path) == team_split["dataset_sha256"]
        )
        for line, row in enumerate(read_rows(path), start=2):
            label, group, item = row["intent"], row["group_id"], row["id"]
            location = f"{path}:{line} ({item})"
            if label not in LABELS:
                raise ValueError(f"{location}: unknown intent {label}")
            if not allow_synthetic and row["source"].casefold().startswith("ai_"):
                raise ValueError(f"{location}: draft or synthetic data in team run")
            if item in ids:
                raise ValueError(f"{location}: duplicate id")
            ids.add(item)
            if groups.setdefault(group, label) != label:
                raise ValueError(f"{location}: conflicting labels for group {group}")

            row["text"] = normalize(row["text"])
            key = " ".join(re.findall(r"\w+|[<>]=?", row["text"]))
            if not any(c.isalpha() for c in key) or len(row["text"]) > 2000:
                raise ValueError(f"{location}: invalid utterance")
            if key in texts:
                raise ValueError(f"{location}: duplicate text of {texts[key]}")
            texts[key] = item
            folded = fold_accents(key)
            if variants.setdefault(folded, group) != group:
                raise ValueError(
                    f"{location}: same accent family as {variants[folded]}"
                )
            rows.append(row)
    return sorted(rows, key=lambda row: row["id"])


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--demo", action="store_true", help="Use only the AI-generated rehearsal corpus"
    )
    mode.add_argument("--inputs", type=Path, nargs="+", help="Reviewed team CSV files")
    args = parser.parse_args()
    dest = output_dir(args.demo) / "intents.csv"
    try:
        ensure_new_dataset(dest.parent)
        rows = prepare(DEMO_FILES if args.demo else args.inputs, demo=args.demo)
        counts = Counter(row["intent"] for row in rows)
        if counts != {label: 120 for label in LABELS}:
            raise ValueError(f"Expected 120 samples per intent, found {dict(counts)}")
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    write_csv(dest, rows)
    print(
        f"{dest.parent.name}: {len(rows)} rows; sources={dict(Counter(row['source'] for row in rows))}"
    )
    print(f"{dest.name} sha256={digest(dest)}")


if __name__ == "__main__":
    main()
