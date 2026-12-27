"""Evaluate a locked team run without refitting, tuning or publishing its inputs."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np

from app.ml.encoder import CONFIG_PATH
from app.ml.registry import Dependencies, check_bundle
from app.nlu.intent import load_intent
from app.nlu.scoring import classify

from .eval_intent import ABSTAIN, validation_scores
from .lock_intent import MODELS
from .prepare import LABELS, digest, output_dir, prepare, read_rows
from .rules import predict_rule
from .split import development_data


def _locked_models(folder):
    revision = json.loads(CONFIG_PATH.read_bytes())["revision"]
    # Recheck the selection, evidence and SHA-256 chain before reading holdouts.
    selected, report, _ = check_bundle(
        folder, Dependencies(rules="offline", faq="offline", encoder=revision)
    )
    models = {selected.name: selected}
    for name in MODELS:
        if name not in models:
            models[name] = load_intent(folder, candidate=name, encoder_version=revision)
    return selected.name, models, report


def _holdout(folder):
    train, validation, split = development_data(folder, demo=False)
    meta = split["parts"]["test"]
    path = folder / "test.csv"
    if digest(path) != meta["sha256"]:
        raise ValueError("The locked test split changed")
    rows = read_rows(path)
    if [r["id"] for r in rows] != meta["ids"] or Counter(r["intent"] for r in rows) != {
        label: 18 for label in LABELS
    }:
        raise ValueError("Expected the 144 locked test IDs and 18 examples per intent")
    seen = {r["group_id"] for r in train + validation}
    if seen.intersection(r["group_id"] for r in rows):
        raise ValueError("Test families overlap development data")
    return train + validation + rows, rows, meta["sha256"], split


def _check_external(external, team):
    authors = {r["source"] for r in external}
    if len(authors) != 8 or Counter((r["source"], r["intent"]) for r in external) != {
        (source, label): 1 for source in authors for label in LABELS
    }:
        raise ValueError(
            "H1 requires eight external authors and one row per intent each"
        )
    all_groups = {r["group_id"] for r in external}
    if len(all_groups) != 64 or all_groups.intersection(r["group_id"] for r in team):
        raise ValueError("H1 requires 64 new families")
    if authors.intersection(r["source"] for r in team):
        raise ValueError("H1 authors must be external to the team")


def _annotations(path, rows):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["id", "no_accents", "typo"]:
            raise ValueError("Expected H2 annotations with id,no_accents,typo")
        marked = {}
        for item in reader:
            key = item["id"]
            flags = (item["no_accents"], item["typo"])
            if None in item or key in marked or not set(flags) <= {"0", "1"}:
                raise ValueError("Expected one H2 annotation per ID with 0/1 flags")
            marked[key] = flags
    if set(marked) != {r["id"] for r in rows}:
        raise ValueError("H2 annotations must cover exactly the locked test IDs")
    return marked


def _predictions(rows, models):
    texts = [r["text"] for r in rows]
    raw = {"M0": [predict_rule(text) or ABSTAIN for text in texts]}
    final = raw.copy()
    for name, model in models.items():
        features = model.pipeline["features"].transform(texts)
        labels, scores = classify(model.pipeline["classifier"], features)
        raw[name] = labels.tolist()
        final[name] = np.where(scores <= model.threshold, ABSTAIN, labels).tolist()
    return raw, final


def _paired(rows, predictions, names):
    correct = {
        name: {
            row["id"]
            for row, value in zip(rows, predictions[name], strict=True)
            if row["intent"] == value
        }
        for name in names
    }
    a, b = names
    return {
        "size": len(rows),
        "correct": {k: len(v) for k, v in correct.items()},
        "only_correct": {
            a: sorted(correct[a] - correct[b]),
            b: sorted(correct[b] - correct[a]),
        },
    }


def evaluate(
    folder: Path, *, external: Path | None = None, annotations: Path | None = None
):
    selected, models, report = _locked_models(folder)
    team, rows, test_sha, split = _holdout(folder)
    source = folder / "intents.csv"
    # Check for exact and accent-only duplicates across both sources.
    prepared = prepare(
        [source] + ([external] if external else []), demo=False, team_split=split
    )
    team_ids = {r["id"] for r in team}
    if sorted(team, key=lambda r: r["id"]) != [
        r for r in prepared if r["id"] in team_ids
    ]:
        raise ValueError("Partitions differ from the team corpus")
    if external:
        outside = [r for r in prepared if r["id"] not in team_ids]
        _check_external(outside, team)
    marks = _annotations(annotations, rows) if annotations else {}
    raw, final = _predictions(rows, models)
    result = {
        "selected": selected,
        "selection_sha256": digest(folder / "tuned/selection.lock.json"),
        "test_sha256": test_sha,
        "encoder_version": report["encoder_version"],
        "raw": {k: validation_scores(rows, v) for k, v in raw.items()},
        "with_clarification": {k: validation_scores(rows, v) for k, v in final.items()},
    }
    if external:
        _, predictions = _predictions(outside, {selected: models[selected]})
        result["h1"] = {
            "external_sha256": digest(external),
            "with_clarification": {
                k: validation_scores(outside, v) for k, v in predictions.items()
            },
            **_paired(outside, predictions, ("M0", selected)),
        }
    if annotations:
        indices = [i for i, r in enumerate(rows) if "1" in marks[r["id"]]]
        group = [rows[i] for i in indices]
        result["h2"] = {
            "annotations_sha256": digest(annotations),
            "no_accents": sum(flags[0] == "1" for flags in marks.values()),
            "typo": sum(flags[1] == "1" for flags in marks.values()),
        }
        for name, guesses in (("raw", raw), ("with_clarification", final)):
            subset = {k: [guesses[k][i] for i in indices] for k in ("M1", "M2")}
            result["h2"][name] = _paired(group, subset, ("M1", "M2"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--external", type=Path, help="H1 external intent CSV")
    parser.add_argument("--annotations", type=Path, help="H2 flags for every test ID")
    args = parser.parse_args()
    try:
        if args.out.exists():
            raise FileExistsError("Refusing to overwrite an existing report")
        report = evaluate(
            output_dir(False), external=args.external, annotations=args.annotations
        )
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
