"""Fit offline classifiers on train only and compare them to M0 on validation."""

import argparse
import json
import platform
from pathlib import Path

import joblib
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer, Normalizer, StandardScaler
from sklearn.svm import LinearSVC

from app.nlu.accents import RestoreAccents
from app.nlu.features import minilm_features, normalize
from app.nlu.intent_context import tagged_intent_context
from app.nlu.scoring import M3LinearSVC

from .eval_intent import ABSTAIN, validation_scores
from .prepare import LABELS, digest, ensure_unlocked
from .rules import predict_rule
from .split import development_data
from .tuning import tune_pipeline


def word_features() -> TfidfVectorizer:
    return TfidfVectorizer(
        preprocessor=normalize, ngram_range=(1, 2), token_pattern=r"(?u)\b\w+\b"
    )


def build_model(name: str) -> Pipeline:
    if name == "M1":
        return Pipeline(
            [("features", word_features()), ("classifier", MultinomialNB(alpha=1.0))]
        )
    if name == "M3":
        # Learn the accent dictionary only on train. Keep the shared encoder frozen.
        features = Pipeline(
            [
                ("accents", RestoreAccents()),
                ("context", FunctionTransformer(tagged_intent_context)),
                ("minilm", FunctionTransformer(minilm_features)),
                ("center", StandardScaler(with_std=False)),
                ("normalize", Normalizer()),
            ]
        )
    elif name == "SVC_WORD":
        features = word_features()
    elif name == "M2":
        characters = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), preprocessor=normalize
        )
        features = FeatureUnion([("word", word_features()), ("char", characters)])
    else:
        raise ValueError(f"Unknown intent model {name}")
    classifier = M3LinearSVC if name == "M3" else LinearSVC
    return Pipeline(
        [
            ("features", features),
            ("classifier", classifier(C=1.0, random_state=42, max_iter=5000)),
        ]
    )


def train(
    folder: Path,
    *,
    demo: bool,
    encoder_version: str | None = None,
    tune: bool = False,
    cache_embeddings: bool = False,
) -> dict:
    if cache_embeddings and not (tune and encoder_version):
        raise ValueError("Embedding cache requires M3 tuning")
    if encoder_version is not None:
        from app.retrieval.minilm import EncoderSpec

        if encoder_version != EncoderSpec.local().revision:
            raise ValueError("M3 requires the configured MiniLM revision")
    ensure_unlocked(folder)
    learning, validation, split = development_data(folder, demo=demo)
    dest = folder / "tuned" if tune else folder
    dest.mkdir(exist_ok=True)
    texts = [row["text"] for row in learning]
    labels = [row["intent"] for row in learning]
    queries = [row["text"] for row in validation]
    # Abstentions stay in the denominator, but are not a ninth target class.
    predictions = {"M0": [predict_rule(q) or ABSTAIN for q in queries]}
    fitted = {}
    tuning = {}
    if tune:
        _, _, tuning["SVC_WORD"] = tune_pipeline(
            "SVC_WORD", build_model("SVC_WORD"), texts, labels, validation
        )
    for name in ("M1", "M2", "M3") if encoder_version else ("M1", "M2"):
        pipeline = build_model(name)
        if tune:
            pipeline, predictions[name], tuning[name] = tune_pipeline(
                name,
                pipeline,
                texts,
                labels,
                validation,
                cache_dir=folder / "embedding-cache"
                if cache_embeddings and name == "M3"
                else None,
            )
        else:
            pipeline.fit(texts, labels)
            predictions[name] = pipeline.predict(queries).tolist()
        fitted[name] = pipeline

    # A missing encoder must not overwrite previously measured M1/M2 artifacts.
    artifacts = {}
    for name, pipeline in fitted.items():
        path = dest / f"{name}.joblib"
        joblib.dump(pipeline, path, compress=3)
        artifacts[path.name] = digest(path)

    report = {
        "mode": split["mode"],
        "encoder_version": encoder_version,
        "tuning": tuning,
        "dataset_sha256": split["dataset_sha256"],
        "split_sha256": digest(folder / "split.json"),
        "seed": split["seed"],
        "python": platform.python_version(),
        "scikit_learn": sklearn.__version__,
        "train_size": len(learning),
        "validation_size": len(validation),
        "labels": LABELS,
        "artifacts": artifacts,
        "validation": {
            name: validation_scores(validation, values)
            for name, values in predictions.items()
        },
        "predictions": [
            {
                "id": row["id"],
                "expected": row["intent"],
                **{name: pred[i] for name, pred in predictions.items()},
            }
            for i, row in enumerate(validation)
        ],
    }
    (dest / "validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tune", action="store_true", help="Tune candidates into a separate directory"
    )
    parser.add_argument(
        "--encoder-version", help="Also run M3 with this shared encoder revision"
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--demo", action="store_true", help="Use the original rehearsal split"
    )
    source.add_argument(
        "--intent-v1",
        action="store_true",
        help="Use the pinned synthetic split with local MiniLM",
    )
    parser.add_argument(
        "--cache-embeddings",
        action="store_true",
        help="Reuse local MiniLM features when tuning",
    )
    args = parser.parse_args()
    try:
        from .intent_v1 import training_source

        folder, demo, revision = training_source(args)
        report = train(
            folder,
            demo=demo,
            cache_embeddings=args.cache_embeddings,
            encoder_version=revision,
            tune=args.tune,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        f"{report['mode']} | train: {report['train_size']} | validation: {report['validation_size']}"
    )
    for name, score in report["validation"].items():
        print(
            f"{name}: correct={score['correct']} unmatched={score['unmatched']} "
            f"accuracy={score['accuracy']:.4f} macro_precision={score['macro_precision']:.4f} "
            f"macro_recall={score['macro_recall']:.4f} macro_f1={score['macro_f1']:.4f}"
        )
    for name, item in report["tuning"].items():
        print(
            f"{name} {item['params']} margin={item['threshold']:.5f} "
            f"clarified={item['ambiguous_asked']}/{item['ambiguous_total']} "
            f"macro_f1_after={item['with_clarification']['macro_f1']:.4f}"
        )


if __name__ == "__main__":
    main()
