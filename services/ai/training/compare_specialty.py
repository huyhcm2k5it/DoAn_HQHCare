"""Compare four specialty approaches offline. Keep the deployed v2 bundle intact."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import sklearn
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.svm import LinearSVC

from app.ml.registry import version_id
from app.nlu.departments import NAMES
from app.nlu.features import minilm_features
from app.retrieval.minilm import EncoderSpec
from training.eval_specialty import measure, report
from training.prepare import digest
from training.prepare_specialty import DATA, MANIFEST, checked_parts, manifest
from training.specialty_feedback import load_reviews
from training.train_intent import build_model
from training.train_specialty import decisions, fit, predict, vectors

CS = (1.0, 0.25, 4.0)
LABELS = sorted(NAMES)


def summarize(rows, predictions):
    scores = measure(rows, predictions)
    return {k: scores[k] for k in ("correct", "wrong", "asked", "macro_f1")}


def tune(train, validation, encode, revision):
    texts, y, groups = zip(*train, strict=True)
    queries, _, held = zip(*validation, strict=True)
    if set(groups) & set(held):
        raise ValueError("Overlapping validation groups")
    folds = list(
        StratifiedGroupKFold(5, shuffle=True, random_state=17).split(texts, y, groups)
    )
    results = {}
    models = {}
    for name in ("S1", "S2"):
        start = perf_counter()
        trials = []
        for value in (1.0, 0.1, 0.5, 2.0) if name == "S1" else CS:
            for n in (1, 2) if name == "S1" else (2,):
                params = (
                    {"features__ngram_range": (1, n), "classifier__alpha": value}
                    if name == "S1"
                    else {"classifier__C": value}
                )
                model = build_model("M" + name[1]).set_params(**params)
                # Fit the vocabulary and IDF separately in each training fold.
                cv = cross_val_predict(model, list(texts), y, cv=folds)
                trials.append(
                    {
                        "params": params,
                        "cv_macro_f1": float(
                            f1_score(y, cv, labels=LABELS, average="macro")
                        ),
                    }
                )
        best = max(trials, key=lambda t: t["cv_macro_f1"])
        models[name] = (
            build_model("M" + name[1]).set_params(**best["params"]).fit(texts, y)
        )
        results[name] = {
            "selected": best,
            "trials": trials,
            "validation": summarize(validation, models[name].predict(queries).tolist()),
            "seconds": perf_counter() - start,
        }

    start = perf_counter()
    # MiniLM is frozen. Reuse these two batches for every C and margin.
    x = vectors(encode, list(texts))
    vx = vectors(encode, list(queries))
    encoding = perf_counter() - start

    def cached(batch):
        if batch == list(texts):
            return x
        if batch == list(queries):
            return vx
        raise ValueError("Unexpected batch during training")

    candidates = {}
    trials = []
    for c in (*CS, 2.0, 8.0):
        model = fit(train, validation, cached, revision, c=c)
        candidates[c] = model
        val = predict(model, cached, list(queries), revision)
        scores = cross_val_predict(
            LinearSVC(C=c, random_state=17), x, y, cv=folds, method="decision_function"
        )
        cv = [
            p.code or "?"
            for p in decisions(scores, LABELS, model["minimum"], model["margin"])
        ]
        trials.append(
            {
                "C": c,
                "minimum": model["minimum"],
                "margin": model["margin"],
                "cv": summarize(train, cv),
                "validation": summarize(validation, val),
            }
        )
    best = select(trials)
    models["S3"] = candidates[best["C"]]
    results["S3"] = {
        "selected": best,
        "trials": trials,
        "encoding_seconds": encoding,
        "seconds": perf_counter() - start,
    }
    return models, results


def select(trials):
    # Apply the team's utility rule without increasing mistakes relative to C=1.
    base = next(t for t in trials if t["C"] == 1)

    def eligible(t):
        return all(t[k]["wrong"] <= base[k]["wrong"] for k in ("cv", "validation"))

    def rank(t):
        v = t["validation"]
        return (
            v["correct"] - v["wrong"],
            -v["wrong"],
            v["macro_f1"],
            t["cv"]["macro_f1"],
        )

    return max(filter(eligible, trials), key=rank)


def evaluate(models, rows, encode, revision):
    texts = [t for t, _, _ in rows]
    x = vectors(encode, texts)
    svc = models["S3"]
    result = report(rows, svc, lambda _: x, revision)
    raw = np.array(svc["labels"])[
        (x @ np.asarray(svc["weights"]).T + svc["bias"]).argmax(axis=1)
    ]
    return {
        "S0": result["dictionary"],
        **{k: measure(rows, models[k].predict(texts).tolist()) for k in ("S1", "S2")},
        "S3": result["svc"],
        "S3_before_threshold": measure(rows, raw.tolist()),
        "combined": result["combined"],
    }


def save(folder, name, obj):
    with (folder / name).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(obj, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=version_id)
    parser.add_argument("--feedback", type=Path)
    args = parser.parse_args()
    dest = Path("artifacts/specialty-experiments") / args.run
    if dest.exists():
        parser.error("Run exists. Choose a new ID.")
    parts = checked_parts()
    feedback_hash = digest(args.feedback) if args.feedback else None
    extra = load_reviews(args.feedback, parts) if args.feedback else []
    revision = EncoderSpec.local().revision
    models, dev = tune(
        parts["train"] + extra, parts["validation"], minilm_features, revision
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp) / args.run
        folder.mkdir()
        save(folder, "development.json", dev)
        bundle = models["S3"]
        bundle["dataset"] = manifest(parts)["sha256"]
        if extra:
            bundle["feedback_sha256"] = feedback_hash
        save(folder, "specialty-model.json", bundle)
        (folder / "approved-phrases.json").write_bytes(
            (DATA / "approved-phrases.json").read_bytes()
        )
        save(
            folder,
            "selection.json",
            {
                "run": args.run,
                "encoder": revision,
                "sklearn": sklearn.__version__,
                "split_sha256": digest(MANIFEST),
                "dataset": bundle["dataset"],
                "feedback_count": len(extra),
                "feedback_sha256": feedback_hash,
                "selected": {k: r["selected"] for k, r in dev.items()},
                "files": {p.name: digest(p) for p in folder.iterdir()},
            },
        )
        # Only measure the fixed test split after writing the selection.
        results = evaluate(models, parts["test"], minilm_features, revision)
        save(folder, "evaluation.json", results)
        if extra and (
            extra != load_reviews(args.feedback, parts)
            or digest(args.feedback) != feedback_hash
        ):
            raise ValueError("Feedback changed during training")
        folder.rename(dest)
    for k, v in results.items():
        print(k, v["correct"], v["wrong"], v["asked"], round(v["macro_f1"], 4))


if __name__ == "__main__":
    main()
