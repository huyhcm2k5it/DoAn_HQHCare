import shutil
from collections import Counter

import pytest

from training.intent_v1 import SOURCE, materialize
from training.prepare import DEMO_FILES, LABELS, prepare, read_rows
from training.split import development_data, partition


def test_v1_sources_and_separation(tmp_path):
    folder = tmp_path / "snapshot"
    materialize(folder)
    materialize(folder)
    train, validation, split = development_data(folder, demo=True)
    assert (len(train), len(validation)) == (672, 144)
    assert split["version"] == "intent-v1" and split["mode"] == "demo"
    rows = read_rows(folder / "intents.csv")
    assert Counter((r["source"], r["intent"]) for r in rows) == {
        (f"ai_draft_{author}", label): 40
        for author in ("huy", "quan", "hung")
        for label in LABELS
    }
    assert len({r["group_id"] for r in rows}) == 265
    old = partition(prepare(DEMO_FILES, demo=True), 42)
    seen = {r["id"] for part in ("train", "validation") for r in old[part]}
    assert not seen.intersection(split["parts"]["test"]["ids"])
    with pytest.raises(ValueError, match="draft or synthetic"):
        prepare([folder / "intents.csv"], demo=False)
    with pytest.raises(ValueError, match="provenance"):
        development_data(folder, demo=False)


@pytest.mark.parametrize("name", ["intents.csv", "split.json"])
def test_changed_inputs_rejected(tmp_path, name):
    source = tmp_path / "changed"
    shutil.copytree(SOURCE, source)
    with (source / name).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="Changed"):
        materialize(tmp_path / "output", source)


def test_do_not_overwrite_an_existing_experiment(tmp_path):
    folder = tmp_path / "snapshot"
    materialize(folder)
    path = folder / "validation.csv"
    path.write_bytes(b"existing")
    with pytest.raises(ValueError, match="Existing split"):
        materialize(folder)
    assert path.read_bytes() == b"existing"
