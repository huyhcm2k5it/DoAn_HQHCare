import json
import shutil
from collections import Counter

import pytest
from sqlalchemy import text

from app.ml.registry import store_dataset
from training.intent_v1 import SOURCE, SPLIT_SHA, materialize
from training.prepare import (
    APPROVED_V1_SHA,
    DEMO_FILES,
    LABELS,
    digest,
    prepare,
    read_rows,
    write_csv,
)
from training.split import create_split, development_data, partition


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


def test_approved_snapshot_keeps_the_entire_original_split(tmp_path, migrated):
    folder = tmp_path / "team"
    materialize(folder, team=True)
    materialize(folder, team=True)
    split_file = folder / "split.json"
    raw = json.loads((SOURCE / "split.json").read_bytes())
    assert digest(split_file) == APPROVED_V1_SHA
    train, validation, split = development_data(folder, demo=False)
    assert (len(train), len(validation)) == (672, 144)
    assert split["approval"]["original_split_sha256"] == SPLIT_SHA
    assert split["approval"]["approved_by"] == "Huy"
    assert split["approval"]["origin"] == "ai_generated"
    assert split["parts"] == raw["parts"]
    assert digest(folder / "intents.csv") == raw["dataset_sha256"]
    with migrated.begin() as conn:
        store_dataset(conn, folder, "intent-v1", split, digest(split_file))
        counts = conn.execute(
            text("SELECT source, count(*) FROM dataset_samples GROUP BY source")
        )
        assert dict(counts.all()) == {
            f"ai_draft_{name}": 320 for name in ("huy", "quan", "hung")
        }
    # Training does not need to open the held-out file.
    (folder / "test.csv").rename(tmp_path / "sealed.csv")
    assert development_data(folder, demo=False)[2] == split


def test_generic_commands_cannot_replace_the_approved_dataset(tmp_path, monkeypatch):
    import sys

    from training import prepare as importer

    folder = tmp_path / "team"
    materialize(folder, team=True)
    before = {file.name: digest(file) for file in folder.iterdir()}
    monkeypatch.setattr(importer, "output_dir", lambda demo: folder)
    monkeypatch.setattr(sys, "argv", ["prepare", "--demo"])
    with pytest.raises(SystemExit):
        importer.main()
    with pytest.raises(ValueError, match="frozen"):
        create_split(folder, demo=False)
    assert {file.name: digest(file) for file in folder.iterdir()} == before


def test_approval_does_not_cover_other_synthetic_files(tmp_path):
    folder = tmp_path / "team"
    materialize(folder, team=True)
    corpus = folder / "intents.csv"
    split = json.loads((folder / "split.json").read_bytes())
    external = tmp_path / "h1.csv"
    write_csv(
        external,
        [
            {
                "id": "extra",
                "intent": LABELS[0],
                "text": "câu mới riêng cho bài thử",
                "source": "ai_extra",
                "group_id": "other",
            }
        ],
    )
    with pytest.raises(ValueError, match="synthetic"):
        prepare([corpus, external], demo=False, team_split=split)
    changed = tmp_path / "changed.csv"
    changed.write_bytes(corpus.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="synthetic"):
        prepare([changed], demo=False, team_split=split)
    with pytest.raises(ValueError, match="synthetic"):
        prepare(DEMO_FILES, demo=False, team_split=split)


@pytest.mark.parametrize("field", ["approval", "parts", "version"])
def test_edits_do_not_inherit_approval(tmp_path, field):
    folder = tmp_path / "team"
    materialize(folder, team=True)
    path = folder / "split.json"
    split = json.loads(path.read_bytes())
    if field == "approval":
        split.pop("approval")
    elif field == "parts":
        split["parts"]["test"]["ids"].reverse()
    else:
        split["version"] = "intent-v2"
    path.write_text(json.dumps(split), encoding="utf8")
    with pytest.raises(ValueError, match="approval"):
        development_data(folder, demo=False)


def test_wrong_approval_file_does_not_create_a_team_run(tmp_path):
    source = tmp_path / "changed"
    shutil.copytree(SOURCE, source)
    (source / "approval.json").write_text('{"status":"approved"}', encoding="utf8")
    with pytest.raises(ValueError, match="approval"):
        materialize(tmp_path / "team", source, team=True)
    assert not (tmp_path / "team").exists()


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
