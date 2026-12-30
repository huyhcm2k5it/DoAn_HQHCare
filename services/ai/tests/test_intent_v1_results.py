"""Check the committed M3 experiment without loading joblib, MiniLM or chat text."""

import csv
import json
from pathlib import Path

import pytest

from training.eval_intent import COLUMNS, validation_scores
from training.intent_v1 import SOURCE
from training.lock_intent import MODELS, choose
from training.prepare import APPROVED_V1_SHA, LABELS, digest

RESULTS = Path(__file__).resolve().parents[1] / "docs/results/intent-v1"


def read(name):
    return json.loads((RESULTS / name).read_bytes())


def test_v1_decision_and_h2_match_the_scored_snapshot():
    lock = read("selection.lock.json")
    dev = read("development.json")
    test = read("evaluation.json")
    split = json.loads((SOURCE / "split.json").read_bytes())
    assert lock["split_sha256"] == dev["split_sha256"] == APPROVED_V1_SHA
    assert test["selection_sha256"] == digest(RESULTS / "selection.lock.json")
    assert test["test_sha256"] == split["parts"]["test"]["sha256"]
    assert dev["dataset_sha256"] == split["dataset_sha256"]
    assert test["encoder_version"] == dev["encoder_version"]
    assert dev["independent"] is False
    assert (dev["warmup"], dev["measured"]) == (20, 200)
    tuning = {}
    for name in MODELS:
        sample = dev["models"][name]
        assert len(sample["api_ms"]) == 200
        assert sorted(sample["api_ms"])[189] == lock["models"][name]["api_p95_ms"]
        tuning[name] = {
            "with_clarification": {"macro_f1": sample["validation_macro_f1"]}
        }
    assert (
        choose(tuning, lock["models"]) == lock["selected"] == test["selected"] == "M3"
    )
    assert digest(RESULTS / "h2.csv") == test["h2"]["annotations_sha256"]
    with (RESULTS / "h2.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["id"] for r in rows] == split["parts"]["test"]["ids"]
    assert (
        sum("1" in (r["no_accents"], r["typo"]) for r in rows)
        == test["h2"]["raw"]["size"]
    )


@pytest.mark.parametrize("section", ["raw", "with_clarification"])
def test_v1_metrics_reproduce_from_confusion_counts(section):
    results = read("evaluation.json")[section]
    assert set(results) == {"M0", *MODELS}
    for stats in results.values():
        rows, guesses = [], []
        for label, counts in zip(LABELS, stats["confusion"]["counts"], strict=True):
            assert sum(counts) == 18
            for predicted, count in zip(COLUMNS, counts, strict=True):
                rows.extend([{"intent": label}] * count)
                guesses.extend([predicted] * count)
        assert validation_scores(rows, guesses) == stats
