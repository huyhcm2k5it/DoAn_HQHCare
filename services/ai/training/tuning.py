"""Select model-specific parameters and clarification margins on development data."""

from copy import deepcopy

import numpy as np
from sklearn.metrics import f1_score

from app.nlu.scoring import classify

from .eval_intent import ABSTAIN, validation_scores
from .prepare import LABELS

# Synthetic development prompts lacking context, never used for classifier fitting.
AMBIGUOUS = (
    "cái đó",
    "hả",
    "cái kia thì sao",
    "như cũ đi",
    "để xem đã",
    "chưa rõ",
    "vậy à",
    "rồi sao nữa",
    "ý mình khác",
    "được không",
    "vẫn vậy",
    "ừm",
)
MAX_F1_DROP = 0.02


def calibrate(validation, labels, margins):
    n = len(validation)
    expected = [r["intent"] for r in validation]
    if len(labels) != len(margins) or len(labels) != n + len(AMBIGUOUS):
        raise ValueError("Clarification examples must follow the validation set")
    # Decisions can only change at an observed margin. Large cutoffs that
    # reject more ambiguous prompts are useful only within the F1 budget.
    cuts = sorted({0.0, *margins[n:].tolist()})
    candidates = []
    for cut in cuts:
        predicted = np.where(margins[:n] <= cut, ABSTAIN, labels[:n]).tolist()
        score = f1_score(
            expected, predicted, labels=LABELS, average="macro", zero_division=0
        )
        asked = int((margins[n:] <= cut).sum())
        candidates.append((asked, float(score), -cut, predicted))

    floor = candidates[0][1] - MAX_F1_DROP
    asked, _, negative_cut, predictions = max(c for c in candidates if c[1] >= floor)
    rejected = [i for i, label in enumerate(predictions) if label == ABSTAIN]
    return {
        "threshold": abs(negative_cut),
        "ambiguous_asked": asked,
        "ambiguous_total": len(AMBIGUOUS),
        "unnecessary": sum(labels[i] == expected[i] for i in rejected),
        "errors_prevented": sum(labels[i] != expected[i] for i in rejected),
        "with_clarification": validation_scores(validation, predictions),
        "asked_ids": [validation[i]["id"] for i in rejected],
    }


def tune_pipeline(name, model, texts, targets, validation, *, cache_dir=None):
    queries = [row["text"] for row in validation] + list(AMBIGUOUS)
    expected = [row["intent"] for row in validation]
    trials = []
    best = None
    # Cache one feature matrix per setting, especially for the frozen MiniLM.
    for word_range in [(1, 2), (1, 1)] if name == "M1" else [None]:
        params = {"features__ngram_range": word_range} if word_range else {}
        features = model.set_params(**params)["features"]
        if cache_dir is not None:
            from .embedding_cache import matrices

            train_x, query_x = matrices(features, texts, targets, queries, cache_dir)
        else:
            train_x = features.fit_transform(texts, targets)
            query_x = features.transform(queries)
        key, values = (
            ("alpha", (1.0, 0.1, 0.5, 2.0)) if name == "M1" else ("C", (1.0, 0.25, 4.0))
        )
        if name == "M3":
            values = (1.0, 0.25, 4.0, 2.0, 8.0)
        for value in values:
            config = {**params, f"classifier__{key}": value}
            classifier = model.set_params(**config)["classifier"].fit(train_x, targets)
            labels, margins = classify(classifier, query_x)
            score = float(
                f1_score(
                    expected,
                    labels[: len(expected)],
                    labels=LABELS,
                    average="macro",
                    zero_division=0,
                )
            )
            calibration = calibrate(validation, labels, margins)
            deployed_score = calibration["with_clarification"]["macro_f1"]
            asked = calibration["ambiguous_asked"]
            trials.append(
                {
                    "params": config,
                    "macro_f1": score,
                    "clarified_macro_f1": deployed_score,
                    "ambiguous_asked": asked,
                }
            )
            # Select by the same abstention rule used for real turns.
            rank = (deployed_score, asked, score)
            if best is None or rank > best[0]:
                best = (rank, deepcopy(model), config, labels, calibration)

    _, selected, params, labels, calibration = best
    details = {
        "params": params,
        "trials": trials,
        **calibration,
    }
    return selected, labels[: len(expected)].tolist(), details
