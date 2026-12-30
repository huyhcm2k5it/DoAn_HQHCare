import json
import sys

import pytest

from training import evaluate_locked
from training.lock_intent import lock
from training.prepare import LABELS, digest, read_rows, write_csv


def _external(folder):
    path = folder / "external.csv"
    rows = [
        {
            "id": f"x-{i}-{label}",
            "text": f"private external prompt {label} {i}",
            "intent": label,
            "group_id": f"family-{i}-{label}",
            "source": f"person-{i}",
        }
        for i in range(8)
        for label in LABELS
    ]
    write_csv(path, rows)
    return path


def test_locked_report_covers_both_hypotheses_without_text(team_run, monkeypatch):
    folder, evidence, calls = team_run
    selected = lock(folder, evidence)
    test = folder / "test.csv"
    (folder / "sealed.csv").rename(test)
    external = _external(folder)
    flags = folder / "flags.csv"
    flags.write_text(
        "id,no_accents,typo\n"
        + "".join(
            f"{r['id']},{int(i < 2)},{int(1 <= i <= 2)}\n"
            for i, r in enumerate(read_rows(test))
        ),
        encoding="utf8",
    )
    out = folder / "report.json"
    monkeypatch.setattr(evaluate_locked, "output_dir", lambda demo: folder)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "evaluate_locked",
            "--out",
            str(out),
            "--external",
            str(external),
            "--annotations",
            str(flags),
        ],
    )
    evaluate_locked.main()
    raw = out.read_text(encoding="utf8")
    assert "private external prompt" not in raw and "person-" not in raw
    report = json.loads(raw)
    assert report["selected"] == selected
    assert report["test_sha256"] == digest(test)
    assert (
        set(report["raw"])
        == set(report["with_clarification"])
        == {"M0", "M1", "M2", "M3"}
    )
    assert report["raw"]["M1"]["correct"] == 144
    assert report["with_clarification"]["M0"] == report["raw"]["M0"]
    assert report["h1"]["size"] == 64
    assert set(report["h1"]["only_correct"]) == {"M0", selected}
    assert report["h2"]["no_accents"] == report["h2"]["typo"] == 2
    assert report["h2"]["raw"]["size"] == 3
    assert report["h2"]["raw"]["correct"] == {"M1": 3, "M2": 3}
    assert calls == [672, 156, 144, 64]
    with pytest.raises(SystemExit):
        evaluate_locked.main()
    assert out.read_text(encoding="utf8") == raw


def test_no_holdout_access_until_all_models_and_lock_verified(team_run, monkeypatch):
    folder, evidence, calls = team_run
    with pytest.raises(FileNotFoundError, match="selection.lock.json"):
        evaluate_locked.evaluate(folder)
    lock(folder, evidence)
    wrong = folder / "wrong-revision.json"
    wrong.write_text('{"revision":"wrong"}', encoding="utf8")
    with monkeypatch.context() as m:
        m.setattr(evaluate_locked, "CONFIG_PATH", wrong)
        with pytest.raises(ValueError, match="revision"):
            evaluate_locked.evaluate(folder)
    (folder / "tuned" / "M1.joblib").write_bytes(b"changed")
    with pytest.raises(ValueError, match="model file"):
        evaluate_locked.evaluate(folder)
    assert calls == [672, 156]


def test_rejects_changed_holdout_or_invalid_annotations_before_predicting(team_run):
    folder, evidence, calls = team_run
    lock(folder, evidence)
    test = folder / "test.csv"
    (folder / "sealed.csv").rename(test)
    flags = folder / "flags.csv"
    flags.write_text("id,no_accents,typo\nother,1,1\n", encoding="utf8")
    with pytest.raises(ValueError, match="H2"):
        evaluate_locked.evaluate(folder, annotations=flags)
    bad = _external(folder)
    items = read_rows(bad)
    write_csv(bad, items[:-1])
    with pytest.raises(ValueError, match="H1"):
        evaluate_locked.evaluate(folder, external=bad)
    items[0]["group_id"] = read_rows(test)[0]["group_id"]
    write_csv(bad, items)
    with pytest.raises(ValueError, match="families|conflicting labels"):
        evaluate_locked.evaluate(folder, external=bad)
    test.write_bytes(test.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="test split"):
        evaluate_locked.evaluate(folder)
    assert calls == [672, 156]
