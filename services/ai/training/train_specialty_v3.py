"""Train a candidate package without activating it. Uses the shared real MiniLM."""

import argparse
import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.svm import LinearSVC

from app.ml.registry import version_id
from app.nlu.departments import fold
from app.nlu.features import minilm_features
from app.nlu.specialty_model import (
    LABELS,
    PREPROCESSING_VERSION,
    SpecialtyModel,
    features,
    fit_accents,
    prepare,
    restored,
)
from app.nlu.specialty_policy import NavigationPolicy
from app.retrieval.minilm import EncoderSpec
from training.eval_specialty import measure as department_metrics
from training.prepare_specialty_v3 import DATA, checked

CS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)
CLASS_WEIGHTS = (None, "balanced")
PAIRS = [
    (m, g)
    for m in (0.0, 0.1, 0.2, 0.25, 0.3, 0.4, 0.5)
    for g in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75)
]


def metrics(rows, pred):
    truth = [r[1] for r in rows]
    # ASK_MORE is a learned non-department class. Report wrong suggestions separately.
    suggestions = [
        i for i, v in enumerate(pred) if v not in ("ASK_MORE", "OUT_OF_SCOPE")
    ]
    return {
        "total": len(rows),
        "correct": sum(a == b for a, b in zip(truth, pred, strict=True)),
        "wrong_suggestions": sum(pred[i] != truth[i] for i in suggestions),
        "asked": pred.count("ASK_MORE"),
        "outside": pred.count("OUT_OF_SCOPE"),
        "macro_f1": float(
            f1_score(truth, pred, labels=LABELS, average="macro", zero_division=0)
        ),
        "labels": LABELS,
        "confusion_matrix": confusion_matrix(truth, pred, labels=LABELS).tolist(),
        "departments": department_metrics(
            [r for r in rows if r[1] not in ("ASK_MORE", "OUT_OF_SCOPE")],
            [
                "?" if p in ("ASK_MORE", "OUT_OF_SCOPE") else p
                for r, p in zip(rows, pred, strict=True)
                if r[1] not in ("ASK_MORE", "OUT_OF_SCOPE")
            ],
        ),
    }


def predictions(scores, minimum, gap):
    order = np.argsort(scores, axis=1)
    return [
        LABELS[int(o[-1])]
        if s[o[-1]] > 0 and s[o[-1]] >= minimum and s[o[-1]] - s[o[-2]] >= gap
        else "ASK_MORE"
        for s, o in zip(scores, order, strict=True)
    ]


def fit_features(rows, encode):
    texts = [r[0] for r in rows]
    accents = fit_accents([prepare(t) for t in texts])
    raw = np.asarray(encode(restored(texts, accents)))
    center = raw.mean(0)
    return accents, center, features(texts, accents, center, encode)


def tune(parts, encode, revision, dataset):
    train, valid = parts["train"], parts["validation"]
    texts, y, groups = map(list, zip(*train, strict=True))
    accents, center, x = fit_features(train, encode)
    vx = features([r[0] for r in valid], accents, center, encode)
    folds = []
    for ti, vi in StratifiedGroupKFold(5, shuffle=True, random_state=17).split(
        texts, y, groups
    ):
        # Learn restoration and vector centering separately inside each fold.
        fa, fc, fx = fit_features([train[i] for i in ti], encode)
        folds.append((ti, vi, fx, features([texts[i] for i in vi], fa, fc, encode)))
    trials = []
    models = {}
    for cw in CLASS_WEIGHTS:
        for c in CS:
            clf = LinearSVC(C=c, class_weight=cw, random_state=17, max_iter=5000).fit(
                x, y
            )
            oof = np.zeros((len(train), len(LABELS)))
            for ti, vi, fx, tx in folds:
                fold_clf = LinearSVC(
                    C=c, class_weight=cw, random_state=17, max_iter=5000
                ).fit(fx, [y[i] for i in ti])
                if fold_clf.classes_.tolist() != LABELS:
                    raise ValueError("Missing fold labels")
                oof[vi] = fold_clf.decision_function(tx)
            scores = clf.decision_function(vx)

            def quality(pair, scores=scores, oof=oof):
                vm = metrics(valid, predictions(scores, *pair))
                cm = metrics(train, predictions(oof, *pair))
                return (
                    vm["correct"] - 3 * vm["wrong_suggestions"],
                    -vm["wrong_suggestions"],
                    cm["correct"] - 3 * cm["wrong_suggestions"],
                    -cm["wrong_suggestions"],
                    vm["macro_f1"],
                    cm["macro_f1"],
                )

            pair = max(PAIRS, key=quality)
            key = (c, cw)
            trial = {
                "C": c,
                "class_weight": cw,
                "minimum": pair[0],
                "margin": pair[1],
                "validation": metrics(valid, predictions(scores, *pair)),
                "cv": metrics(train, predictions(oof, *pair)),
            }
            trials.append(trial)
            models[key] = SpecialtyModel(
                preprocessing_version=PREPROCESSING_VERSION,
                encoder=revision,
                labels=LABELS,
                weights=clf.coef_.tolist(),
                bias=clf.intercept_.tolist(),
                center=center.tolist(),
                accents=accents,
                c=c,
                minimum=pair[0],
                margin=pair[1],
                dataset=dataset,
            )
    base = next(t for t in trials if t["C"] == 1.0 and t["class_weight"] is None)
    eligible = [
        t
        for t in trials
        if all(
            t[k]["wrong_suggestions"] <= base[k]["wrong_suggestions"]
            for k in ("cv", "validation")
        )
    ]
    best = max(
        eligible,
        key=lambda t: (
            t["validation"]["correct"] - 3 * t["validation"]["wrong_suggestions"],
            -t["validation"]["wrong_suggestions"],
            t["cv"]["correct"] - 3 * t["cv"]["wrong_suggestions"],
            t["validation"]["macro_f1"],
            t["cv"]["macro_f1"],
        ),
    )
    return models[(best["C"], best["class_weight"])], {
        "selected": best,
        "trials": trials,
    }


def clinical_rows(policy, parts):
    # Only text explicitly reviewed in this policy may enter the optional train batch.
    existing = {r[2] for v in parts.values() for r in v}
    seen = {fold(r[0]) for v in parts.values() for r in v}
    result = []
    for route in policy.routes:
        family = "NAV-" + route.id
        if family in existing:
            raise ValueError("Overlapping reviewed family")
        samples = [(p, route.code or "ASK_MORE", family) for p in route.phrases] + [
            (p, c, family) for p, c in route.choices.items()
        ]
        # Include turn 1 + turn 2 clarification combinations so SVM 2 matches FSM input.
        if route.choices:
            for p in route.phrases:
                for choice, code in route.choices.items():
                    samples.append((f"{p}. {choice}", code, family))
        for row in samples:
            if fold(row[0]) in seen:
                raise ValueError("Overlapping reviewed text")
            seen.add(fold(row[0]))
            result.append(row)
    return result


def checked_symptom_eval(path: Path, parts, clinical=()):
    with path.open(encoding="utf8", newline="") as stream:
        raw_rows = list(csv.DictReader(stream))
    if not raw_rows:
        raise ValueError("Empty symptom evaluation file")
    seen_train_eval = {fold(r[0]) for v in parts.values() for r in v} | {
        fold(r[0]) for r in clinical
    }
    manifest = json.loads(path.with_suffix(".manifest.json").read_bytes())
    if manifest["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest() or manifest[
        "count"
    ] != len(raw_rows):
        raise ValueError("Symptom evaluation manifest mismatch")
    reserved_groups = {r[2] for rows in parts.values() for r in rows} | {
        r[2] for r in clinical
    }
    eval_groups = {}
    seen_eval = set()
    rows = []
    for r in raw_rows:
        target = r["target"]
        key = fold(r["text"])
        if (
            not r["family_id"].strip()
            or r["family_id"] in reserved_groups
            or eval_groups.setdefault(r["family_id"], target) != target
            or target not in LABELS
            or not key
            or key in seen_train_eval
            or key in seen_eval
        ):
            raise ValueError(f"Invalid or overlapping symptom eval row: {r['text']!r}")
        seen_eval.add(key)
        rows.append((r["text"], target, r["family_id"]))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", required=True, type=version_id)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--root", type=Path, default=Path("artifacts/candidates/specialty"))
    p.add_argument("--policy", type=Path)
    p.add_argument("--facility")
    p.add_argument(
        "--research",
        action="store_true",
        help="Explicitly allow unvalidated development labels",
    )
    p.add_argument("--symptom-eval", type=Path)
    args = p.parse_args()
    dest = args.root / args.run
    if dest.exists():
        p.error("Run exists, choose a new ID")
    parts = checked(args.data)
    policy_raw = args.policy.read_bytes() if args.policy else None
    clinical = []
    if policy_raw:
        policy = NavigationPolicy.model_validate_json(policy_raw)
        if policy.decision == "DRAFT" and not args.research:
            p.error("Draft data requires --research; no clinical validation is implied")
        if not policy.current(datetime.now(UTC), args.facility):
            p.error("Policy is not current for this facility")
        clinical = clinical_rows(policy, parts)
        parts["train"] += clinical
    symptom_eval_rows = (
        checked_symptom_eval(args.symptom_eval, parts, clinical)
        if args.symptom_eval
        else None
    )
    sha = hashlib.sha256(
        (args.data / "samples.csv").read_bytes() + (policy_raw or b"")
    ).hexdigest()
    cache = {}

    def encode(texts):
        missing = sorted(set(texts) - cache.keys())
        if missing:
            cache.update(zip(missing, minilm_features(missing), strict=True))
        return np.array([cache[t] for t in texts])

    model, development = tune(parts, encode, EncoderSpec.local().revision, sha)
    args.root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.root) as temp:
        folder = Path(temp) / args.run
        folder.mkdir()

        def save(name, obj):
            (folder / name).write_text(
                json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                encoding="utf8",
                newline="\n",
            )

        save("development.json", development)
        save("specialty-model.json", model.model_dump())
        if policy_raw:
            (folder / "navigation-policy.json").write_bytes(policy_raw)
        save(
            "manifest.json",
            {
                "schema_version": "specialty-release-v3",
                "release": args.run,
                "model_sha256": hashlib.sha256(
                    (folder / "specialty-model.json").read_bytes()
                ).hexdigest(),
                "policy_sha256": hashlib.sha256(policy_raw).hexdigest()
                if policy_raw
                else None,
                "dataset": sha,
                "split_sha256": hashlib.sha256(
                    (args.data / "manifest.json").read_bytes()
                ).hexdigest(),
                "clinical_samples": len(clinical)
                if policy_raw and policy.clinically_validated
                else 0,
                "navigation_training_samples": len(clinical),
                "review_kind": policy.review_kind if policy_raw else None,
                "clinically_validated": bool(
                    policy_raw and policy.clinically_validated
                ),
                "symptom_eval_sha256": hashlib.sha256(
                    args.symptom_eval.read_bytes()
                ).hexdigest()
                if args.symptom_eval
                else None,
                "independent": False,
                "selected": development["selected"],
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
        # Selection is fixed on disk before the held-out labels are evaluated.
        save(
            "evaluation.json",
            metrics(
                parts["test"], model.predict([r[0] for r in parts["test"]], encode)
            ),
        )
        if symptom_eval_rows is not None:
            save(
                "symptom-evaluation.json",
                metrics(
                    symptom_eval_rows,
                    model.predict([r[0] for r in symptom_eval_rows], encode),
                ),
            )
        if args.policy and (
            args.policy.read_bytes() != policy_raw
            or not policy.current(datetime.now(UTC), args.facility)
        ):
            raise ValueError("Policy changed or expired during training")
        from app.ml.specialty_package import seal

        seal(folder)
        import shutil

        shutil.copytree(folder, dest)
    print(dest)
    print(
        json.dumps(
            json.loads((dest / "evaluation.json").read_text("utf8")), ensure_ascii=False
        )
    )
    if (dest / "symptom-evaluation.json").exists():
        print(
            "SYMPTOM_EVAL:",
            json.dumps(
                json.loads((dest / "symptom-evaluation.json").read_text("utf8")),
                ensure_ascii=False,
            ),
        )


if __name__ == "__main__":
    main()
