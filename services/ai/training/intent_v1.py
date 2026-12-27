"""Restore the pinned synthetic intent split without publishing a team model."""

import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .prepare import LABELS, ROOT, digest, prepare, write_csv
from .split import PARTS

SOURCE = ROOT / "data/intents/v1"
OUTPUT = ROOT / "artifacts/intent-v1"
SPLIT_SHA = "9663b7996016b4f59fbdb5eedf760dee015f13b1da61d6a508f90024cf528c59"


def materialize(dest: Path, source: Path = SOURCE) -> None:
    manifest = source / "split.json"
    data = source / "intents.csv"
    if digest(manifest) != SPLIT_SHA:
        raise ValueError("Changed intent-v1 split")
    split = json.loads(manifest.read_text(encoding="utf8"))
    if digest(data) != split["dataset_sha256"]:
        raise ValueError("Changed intent-v1 data")
    rows = {r["id"]: r for r in prepare([data], demo=True)}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp) / "intent-v1"
        stage.mkdir()
        shutil.copyfile(data, stage / data.name)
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
    from .prepare import output_dir

    if not args.intent_v1:
        return output_dir(args.demo), args.demo, args.encoder_version
    from app.retrieval.minilm import EncoderSpec

    if digest(OUTPUT / "split.json") != SPLIT_SHA:
        raise ValueError("Expected the pinned intent-v1 split")
    return OUTPUT, True, args.encoder_version or EncoderSpec.local().revision


if __name__ == "__main__":
    materialize(OUTPUT)
    print("intent-v1: 672 train / 144 validation / 144 test (synthetic)", OUTPUT)
