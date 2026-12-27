"""SVM 2 v2. Keep each service family in one partition, independently per specialty."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from app.nlu.departments import NAMES, canonical, fold

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/specialties/v2"
CSV = DATA / "specialties.csv"
MANIFEST = DATA / "split.json"
RELEASE = ROOT / "artifacts/releases/specialty/v2"
# Original 160-row demo remains reproducible for historical data checks only.
DEMO = [
    ROOT / "data" / name
    for name in (
        "drafts/specialties.csv",
        "drafts/quan/specialties.csv",
        "demo/specialties.csv",
    )
]
LEGACY = {f"DEMO-DEP-{n:02d}" for n in range(4, 8)}


def prepare(paths=(CSV,), *, legacy=False):
    groups = defaultdict(list)
    seen = {}
    sources = {}
    labels = LEGACY if legacy else set(NAMES)
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if reader.fieldnames != ["group_id", "department_code", "text"]:
                raise ValueError("Unexpected specialty CSV columns")
            for row in reader:
                group, code, text = ((row[k] or "").strip() for k in reader.fieldnames)
                if None in row or not group or code not in labels or not fold(text):
                    raise ValueError("Invalid specialty row")
                if sources.setdefault(group, path) != path:
                    raise ValueError("Group spans multiple input files")
                if seen.setdefault(fold(text), group) != group:
                    raise ValueError("Overlapping specialty group")
                groups[group].append((text, code, group))
    for rows in groups.values():
        if (
            len(rows) != 4
            or len({canonical(r[0]) for r in rows}) != 4
            or len({r[1] for r in rows}) != 1
        ):
            raise ValueError("Expected four variants with one department")
    result = {"train": [], "validation": [], "test": []}
    size = 10 if legacy else 30
    for code in sorted(labels):
        ids = sorted(k for k, v in groups.items() if v[0][1] == code)
        if len(ids) != size:
            raise ValueError(f"Expected {size} groups for {code}")
        if legacy:
            import random

            random.Random("specialty-v1-" + code).shuffle(ids)
        else:
            ids.sort(
                key=lambda k: hashlib.sha256(
                    f"specialty-v2-{code}-{k}".encode()
                ).digest()
            )
        for i, group_id in enumerate(ids):
            part = (
                "train"
                if i < size * 7 // 10
                else "validation"
                if i < size * 8 // 10
                else "test"
            )
            result[part].extend(groups[group_id])
    return result


def manifest(parts):
    return {
        "version": "v2",
        "sha256": hashlib.sha256(CSV.read_bytes()).hexdigest(),
        "departments": NAMES,
        "groups": {
            name: sorted({g for _, _, g in rows}) for name, rows in parts.items()
        },
    }


def checked_parts():
    parts = prepare()
    if manifest(parts) != json.loads(MANIFEST.read_text(encoding="utf8")):
        raise ValueError("Specialty data or split differs from the locked v2 manifest")
    return parts


if __name__ == "__main__":
    if MANIFEST.exists():
        parts = checked_parts()
    else:
        parts = prepare()
        with MANIFEST.open("x", encoding="utf8", newline="\n") as out:
            json.dump(manifest(parts), out, indent=2, ensure_ascii=False)
            out.write("\n")
    print({name: len(rows) for name, rows in parts.items()})
