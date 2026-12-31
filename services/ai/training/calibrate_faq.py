"""Compare FAQ threshold candidates on validation only. Never publish a release."""

import hashlib
from itertools import product

from app.retrieval.minilm import EncoderSpec
from training.benchmark_encoder import load_runner
from training.compare_encoder_samples import check_files, read_json
from training.eval_faq import (
    ROOT,
    ValidationRun,
    evaluate,
    fuse,
    run_cli,
    summarize,
    trial,
    trials,
    validate,
)

FOLDS = 6
RRF_K = (60, 30, 10)


def grid(version: str):
    # Start with the original probes so exact ties retain the baseline.
    probes = trials(version)
    profiles = list(probes)
    for floor, gap in product((3, 5, 7, 9, 11), (0.75, 1.5, 2.5, 4)):
        profiles.append(
            trial(method="bm25", faq_version=version, min_score=floor, min_gap=gap)
        )
    for floor, gap in product((0.4, 0.5, 0.6, 0.7), (0.025, 0.05, 0.075, 0.1, 0.15)):
        profiles.append(
            trial(method="minilm", faq_version=version, min_score=floor, min_gap=gap)
        )
    for k, floor, gap, cosine in product(
        RRF_K,
        (0.016, 0.025, 0.030),
        (0.00025, 0.0005, 0.001, 0.002),
        (0.4, 0.5, 0.6, 0.7),
    ):
        # Keep score and gap on the same fraction of the maximum 2/(k+1).
        scale = 61 / (k + 1)
        profiles.append(
            trial(
                method="hybrid",
                faq_version=version,
                rrf_k=k,
                min_cosine=cosine,
                min_score=floor * scale,
                min_gap=gap * scale,
            )
        )
    return list(dict.fromkeys(profiles))


def fold_ids(cases):
    """Stable across input reordering. Each fold holds 8 targets and 1+1 controls."""
    result = {}
    for kind in ("answerable", "ambiguous", "out_of_scope"):
        ids = [case.id for case in cases if case.kind == kind]
        ids.sort(key=lambda code: hashlib.sha256(code.encode()).digest())
        result.update({code: i % FOLDS for i, code in enumerate(ids)})
    return result


def objective(metrics):
    if metrics["errors"]:
        raise ValueError("Cannot select a profile with failed queries")
    wrong = metrics["wrong_answers"] + sum(
        metrics["decisions"][kind].get("ANSWER", 0)
        for kind in ("ambiguous", "out_of_scope")
    )
    exact = metrics["exact_topics"]
    correct = metrics["correct_answers"]
    points = correct + 2 * exact + metrics["rejected"] - 2 * wrong
    return (
        points,
        -wrong,
        exact,
        correct,
        metrics["rejected"],
        metrics["mrr"],
        metrics["recall_at_3"],
    )


def cached_rankings(run, cases, ks, prepare_query):
    # Only query text is used here. No targets, candidate IDs or decisions.
    cache = {("bm25", None): [], ("minilm", None): []}
    for k in ks:
        cache[("hybrid", k)] = []
    for case in cases:
        text = prepare_query(case.query)
        lexical = run.lexical(text)
        cache[("bm25", None)].append([lexical])
        parts = [
            (lexical if part == text else run.lexical(part), dense)
            for part, dense in run.semantic(text)
        ]
        cache[("minilm", None)].append([dense for _, dense in parts])
        for k in ks:
            cache[("hybrid", k)].append(
                [fuse(words, dense, k) for words, dense in parts]
            )
    return cache


def predictions(cache, profile, cases):
    groups = cache[(profile.method, profile.rrf_k)]
    return [
        ValidationRun.assess(case, profile, ranks)
        for case, ranks in zip(cases, groups, strict=True)
    ]


def select_method(profiles, cache, cases, folds):
    rows = {p: predictions(cache, p, cases) for p in profiles}

    def fit(excluded):
        def key(p):
            training = [r for r in rows[p] if folds[r["id"]] != excluded]
            return objective(summarize(training))

        return max(profiles, key=key)

    held_out, splits = [], []
    for i in range(FOLDS):
        fitted = fit(i)
        group = [r for r in rows[fitted] if folds[r["id"]] == i]
        held_out.extend(group)
        splits.append(
            {
                "held_out": [r["id"] for r in group],
                "trial": fitted.model_dump(),
                "metrics": summarize(group),
            }
        )
    chosen = fit(None)
    return chosen, {
        "profiles_checked": len(profiles),
        "baseline": summarize(rows[profiles[0]]),
        "folds": splits,
        "out_of_fold": summarize(held_out),
        "out_of_fold_queries": held_out,
    }


def compare_backend(reference, candidate, cases, profiles):
    comparison = {}
    for profile in profiles:
        if profile.method == "bm25":
            continue
        changes = []
        first = top3 = decisions = 0
        for left, right in zip(
            predictions(reference, profile, cases),
            predictions(candidate, profile, cases),
            strict=True,
        ):
            a, b = ([hit["code"] for hit in row["top3"]] for row in (left, right))
            changed = (left["decision"], left["selected"]) != (
                right["decision"],
                right["selected"],
            )
            first += a[:1] != b[:1]
            top3 += a != b
            decisions += changed
            if changed or a != b:
                changes.append({"id": left["id"], "pytorch": left, "onnx": right})
        comparison[profile.method] = {
            "queries": len(cases),
            "top1_changes": first,
            "ordered_top3_changes": top3,
            "decision_or_topic_changes": decisions,
            "changes": changes,
        }
    return comparison


def local_onnx():
    config = EncoderSpec.local().model_dump()
    base = ROOT / "artifacts/releases/encoders" / config["revision"]
    for name in ("pytorch", "onnx"):
        folder = base / name
        manifest = read_json(folder / "manifest.json")
        if manifest["backend"] != name or any(
            manifest[k] != v for k, v in config.items()
        ):
            raise ValueError(f"Incompatible {name} encoder")
        check_files(folder, manifest["files_sha256"])
    return load_runner("onnx", config)


def calibrate(docs, cases, version):
    validate(docs, cases)
    profiles = grid(version)
    folds = fold_ids(cases)
    if len({p.vocabulary for p in profiles}) != 1:
        raise ValueError("Rankings can only be shared within one vocabulary")
    prepare = profiles[0].prepare_query
    reference = cached_rankings(ValidationRun(docs), cases, RRF_K, prepare)
    selected, diagnostics = [], {}
    for method in ("bm25", "minilm", "hybrid"):
        chosen, details = select_method(
            [p for p in profiles if p.method == method], reference, cases, folds
        )
        selected.append(chosen)
        diagnostics[method] = details

    # The cached sweep does not measure latency. Run all selected profiles live.
    report = evaluate(docs, cases, version, profiles=selected)
    for profile in selected:
        live = report["methods"][profile.method]["queries"]
        cached = predictions(reference, profile, cases)
        if any({**r, "ms": None} != c for r, c in zip(live, cached, strict=True)):
            raise ValueError(f"Cached and live results disagree for {profile.method}")
    winner = max(
        diagnostics, key=lambda name: objective(diagnostics[name]["out_of_fold"])
    )
    onnx = cached_rankings(
        ValidationRun(docs, encode=local_onnx()), cases, RRF_K, prepare
    )
    report.update(
        status="validation_candidate_only",
        candidate=winner,
        calibration=diagnostics,
        backend_comparison=compare_backend(reference, onnx, cases, selected),
    )
    return report


def main():
    report = run_cli(calibrate, __doc__)
    print("Validation candidate:", report["candidate"])


if __name__ == "__main__":
    main()
