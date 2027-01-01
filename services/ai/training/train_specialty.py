"""Fit only on train. Select the abstention margin on validation."""

import argparse
import json
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import f1_score
from sklearn.svm import LinearSVC

from app.nlu.departments import NAMES
from training.prepare_specialty import DATA, RELEASE, checked_parts, manifest


def vectors(encode, texts):
    x = np.asarray(encode(texts), dtype=float)
    if (
        x.shape != (len(texts), 384)
        or not np.isfinite(x).all()
        or not np.allclose(np.linalg.norm(x, axis=1), 1, atol=1e-4)
    ):
        raise ValueError("Expected normalized 384-dimensional MiniLM embeddings")
    return x


@dataclass(frozen=True)
class Prediction:
    code: str | None
    score: float
    gap: float
    ask_again: bool


def decisions(scores, labels, minimum, margin):
    if (
        not np.isfinite(scores).all()
        or not np.isfinite([minimum, margin]).all()
        or margin < 0
    ):
        raise ValueError("Invalid specialty scores or thresholds")
    ranked = np.sort(scores, axis=1)
    result = []
    for i, row in enumerate(ranked):
        top = float(row[-1])
        gap = top - float(row[-2])
        ask = top <= 0 or top < minimum or gap < margin or gap == 0
        result.append(
            Prediction(
                None if ask else labels[int(np.argmax(scores[i]))], top, gap, ask
            )
        )
    return result


def validate_model(model, version):
    """A malformed local release must never yield a department."""
    if (
        not isinstance(model, dict)
        or not version
        or model.get("encoder") != version
        or model.get("labels") != sorted(NAMES)
    ):
        raise ValueError("Incompatible specialty model, retrain with this encoder")
    for key, shape in (
        ("weights", (len(NAMES), 384)),
        ("bias", (len(NAMES),)),
        ("minimum", ()),
        ("margin", ()),
    ):
        value = np.asarray(model.get(key))
        if (
            value.shape != shape
            or value.dtype.kind not in "fiu"
            or not np.isfinite(value).all()
        ):
            raise ValueError(f"Invalid specialty model field {key}")
    if model["margin"] < 0:
        raise ValueError("Invalid specialty margin")


def classify(model, encode, texts, version):
    validate_model(model, version)
    scores = vectors(encode, texts) @ np.asarray(model["weights"]).T + model["bias"]
    if scores.shape != (len(texts), len(NAMES)):
        raise ValueError("Invalid weights")
    return decisions(scores, model["labels"], model["minimum"], model["margin"])


def predict(model, encode, texts, version):
    return [p.code or "?" for p in classify(model, encode, texts, version)]


def fit(train, validation, encode, version, *, c=1.0):
    if not version.strip():
        raise ValueError("Missing encoder version")
    x, y, groups = zip(*train, strict=True)
    if (
        set(y) != set(NAMES)
        or {r[1] for r in validation} != set(NAMES)
        or set(groups).intersection(r[2] for r in validation)
    ):
        raise ValueError("Incomplete labels or overlapping validation groups")
    clf = LinearSVC(C=c, random_state=17).fit(vectors(encode, list(x)), y)
    model = {
        "encoder": version,
        "labels": clf.classes_.tolist(),
        "weights": clf.coef_.tolist(),
        "bias": clf.intercept_.tolist(),
    }
    x, y, _ = zip(*validation, strict=True)
    features = vectors(encode, list(x))

    scores = clf.decision_function(features)

    # Validation utility: +1 correct, -1 wrong, 0 for asking. Prefer fewer
    # errors on a tie. A non-positive winning score must never select a label.
    def quality(pair):
        pred = [p.code or "?" for p in decisions(scores, model["labels"], *pair)]
        correct = sum(a == b for a, b in zip(y, pred, strict=True))
        errors = sum(a != b and b != "?" for a, b in zip(y, pred, strict=True))
        return (
            correct - errors,
            -errors,
            f1_score(y, pred, labels=sorted(NAMES), average="macro", zero_division=0),
        )

    pairs = [
        (minimum, gap)
        for minimum in (0.0, 0.25, 0.5)
        for gap in (0.05, 0.1, 0.2, 0.3, 0.5, 0.75)
    ]
    model["minimum"], model["margin"] = max(pairs, key=quality)
    return model


def options():
    from app.retrieval.minilm import EncoderSpec

    version = EncoderSpec.local().revision
    parser = argparse.ArgumentParser()
    parser.add_argument("--encoder-version", default=version, choices=[version])
    return parser.parse_args().encoder_version


if __name__ == "__main__":
    from app.ml.encoder import encode

    version = options()
    data = checked_parts()
    model = fit(data["train"], data["validation"], encode, version)
    validate_model(model, version)
    model["dataset"] = manifest(data)["sha256"]
    RELEASE.mkdir(parents=True, exist_ok=True)
    (RELEASE / "specialty-model.json").write_text(
        json.dumps(model, allow_nan=False), encoding="utf8"
    )
    # Only curated aliases are eligible. Never turn train/test examples into an allowlist.
    (RELEASE / "approved-phrases.json").write_bytes(
        (DATA / "approved-phrases.json").read_bytes()
    )
    print(f"Model trained on {len(data['train'])} examples: {RELEASE}")
