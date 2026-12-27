"""Offline classifier comparison. Runtime still gates input by the curated phrase list."""

import json

from sklearn.metrics import classification_report, confusion_matrix

from app.nlu.departments import NAMES, dictionary
from training.prepare_specialty import RELEASE, checked_parts, manifest
from training.train_specialty import options, predict


def report(rows, model=None, encode=None, version=None):
    texts, truth, groups = zip(*rows, strict=True)
    labels = sorted(NAMES)

    def measure(pred):
        metrics = classification_report(
            truth, pred, labels=labels, output_dict=True, zero_division=0
        )
        asked = pred.count("?")
        wrong = [i for i, p in enumerate(pred) if p not in ("?", truth[i])]
        correct = len(rows) - asked - len(wrong)
        return {
            "correct": correct,
            "wrong": len(wrong),
            "asked": asked,
            "accuracy": correct / len(rows),
            "answered_accuracy": correct / (len(rows) - asked)
            if asked < len(rows)
            else None,
            "macro_f1": metrics["macro avg"]["f1-score"],
            "per_class": {k: metrics[k] for k in labels},
            "labels": [*labels, "?"],
            "confusion_matrix": confusion_matrix(
                truth, pred, labels=[*labels, "?"]
            ).tolist(),
            "ask_rate": asked / len(rows),
            "wrong_groups": len({groups[i] for i in wrong}),
            "test_groups": len(set(groups)),
        }

    direct = [dictionary(t) or "?" for t in texts]
    out = {"dictionary": measure(direct)}
    if model is not None:
        svc = predict(model, encode, list(texts), version)
        out["svc"] = measure(svc)
        out["combined"] = measure(
            [s if d == "?" else d for d, s in zip(direct, svc, strict=True)]
        )
    return out


if __name__ == "__main__":
    from app.ml.encoder import encode

    version = options()
    data = checked_parts()
    model = json.loads((RELEASE / "specialty-model.json").read_text(encoding="utf8"))
    if model.get("dataset") != manifest(data)["sha256"]:
        raise ValueError("The model does not match this specialty dataset")
    result = report(data["test"], model, encode, version)
    path = RELEASE / "specialty-metrics.json"
    path.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    for name, metrics in result.items():
        print(
            name,
            {
                k: metrics[k]
                for k in ("correct", "wrong", "asked", "accuracy", "macro_f1")
            },
        )
