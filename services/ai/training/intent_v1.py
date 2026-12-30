"""Restore the pinned synthetic split as a rehearsal or as the approved team corpus."""

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .prepare import LABELS, ROOT, approved_v1, digest, output_dir, prepare, write_csv
from .split import PARTS

SOURCE = ROOT / "data/intents/v1"
OUTPUT = ROOT / "artifacts/intent-v1"
SPLIT_SHA = "9663b7996016b4f59fbdb5eedf760dee015f13b1da61d6a508f90024cf528c59"


def materialize(dest: Path, source: Path = SOURCE, *, team: bool = False) -> None:
    manifest = source / "split.json"
    data = source / "intents.csv"
    if digest(manifest) != SPLIT_SHA:
        raise ValueError("Changed intent-v1 split")
    split = json.loads(manifest.read_text(encoding="utf8"))
    if digest(data) != split["dataset_sha256"]:
        raise ValueError("Changed intent-v1 data")
    if team:
        approval = json.loads((source / "approval.json").read_bytes())
        split.update(mode="team", approval=approval)
        approved_v1(split)
    rows = {
        r["id"]: r
        for r in prepare([data], demo=not team, team_split=split if team else None)
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "intent-v1"
        stage.mkdir()
        shutil.copyfile(data, stage / data.name)
        if team:
            (stage / manifest.name).write_text(
                json.dumps(split, sort_keys=True, indent=2) + "\n",
                encoding="utf8",
                newline="\n",
            )
        else:
            shutil.copyfile(manifest, stage / manifest.name)
        groups = set()
        for name in PARTS:
            meta = split["parts"][name]
            subset = [rows.pop(i) for i in meta["ids"]]
            expected = {k: 84 if name == "train" else 18 for k in LABELS}
            families = {r["group_id"] for r in subset}
            if families & groups or Counter(r["intent"] for r in subset) != expected:
                raise ValueError(f"Overlapping groups or invalid labels in {name}")
            groups.update(families)
            path = stage / f"{name}.csv"
            write_csv(path, subset)
            if digest(path) != meta["sha256"]:
                raise ValueError(f"Unexpected digest for {name}")
        if rows:
            raise ValueError("Unassigned intent examples")
        if dest.exists():
            if any(
                not (dest / f.name).is_file() or digest(dest / f.name) != digest(f)
                for f in stage.iterdir()
            ):
                raise ValueError(
                    "Existing split differs. Preserve it before restoring v1."
                )
        else:
            stage.rename(dest)


def training_source(args):
    if not args.intent_v1:
        return output_dir(args.demo), args.demo, args.encoder_version
    from app.retrieval.minilm import EncoderSpec

    if digest(OUTPUT / "split.json") != SPLIT_SHA:
        raise ValueError("Expected the pinned intent-v1 split")
    return OUTPUT, True, args.encoder_version or EncoderSpec.local().revision


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--team",
        action="store_true",
        help="Restore the exact Huy-approved intent-v1 dataset to artifacts/team",
    )
    args = parser.parse_args()
    destination = output_dir(False) if args.team else OUTPUT
    try:
        materialize(destination, team=args.team)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("intent-v1: 672 train / 144 validation / 144 test (synthetic)", destination)
