"""Offline FAQ validation only. Does not publish indexes or open the test set."""

import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, TypeAdapter

from app.ml import encoder
from app.nlu.departments import fold
from app.retrieval.chunking import QueryTooLong, query_spans
from app.retrieval.decision import Thresholds
from app.retrieval.faq import BM25_PARAMETERS, FAQVersion, Text, tokens
from app.retrieval.minilm import EncoderSpec
from app.retrieval.scoring import Score, bm25_scores, cosine_scores, rrf_scores

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "artifacts/demo/faq"


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Text
    query: Text
    kind: Literal["answerable", "ambiguous", "out_of_scope"]
    faq_id: str
    candidate_ids: str
    source: Text
    status: Literal["needs_review", "approved"]

    @property
    def choices(self) -> list[str]:
        return self.candidate_ids.split("|") if self.candidate_ids else []


def draft_corpus(payload: bytes) -> dict[str, tuple[str, str]]:
    """Keep drafts outside FAQVersion, even for an in-memory evaluation."""
    rows = TypeAdapter(list[dict[str, str]]).validate_json(payload)
    required = {"id", "question", "draft_answer", "source", "draft_source", "status"}
    optional = {
        "version",
        "facility",
        "valid_from",
        "valid_to",
        "intent",
        "group",
        "source_type",
    }
    docs = {}
    for row in rows:
        if row.keys() - required - optional or any(
            not row.get(k, "").strip() for k in required
        ):
            raise ValueError("Unexpected draft fields or missing provenance")
        if row["status"] != "needs_review" or row["id"] in docs:
            raise ValueError("Invalid or repeated draft")
        docs[row["id"]] = (row["question"], row["draft_answer"])
    return docs


def approved_corpus(
    payload: bytes, facility: str, at: str
) -> dict[str, tuple[str, str]]:
    instant = TypeAdapter(AwareDatetime).validate_python(at)
    versions = TypeAdapter(list[FAQVersion]).validate_json(payload)
    docs = {}
    seen = set()
    for row in versions:
        if not row.eligible(facility, instant):
            continue
        if row.faq_code in docs or row.version_id in seen:
            raise ValueError("Conflicting active FAQ versions")
        seen.add(row.version_id)
        docs[row.faq_code] = (row.question, row.answer)
    return docs


def validate(docs: dict[str, tuple[str, str]], cases: list[Case]) -> None:
    if len(docs) != 48 or Counter(c.kind for c in cases) != {
        "answerable": 48,
        "ambiguous": 6,
        "out_of_scope": 6,
    }:
        raise ValueError("Expected 48 FAQs and 48/6/6 validation queries")
    targets = Counter(c.faq_id for c in cases if c.kind == "answerable")
    if targets != dict.fromkeys(docs, 1):
        raise ValueError("Expected one validation target per FAQ")
    seen_ids = set(docs)
    seen_texts = {fold(text) for pair in docs.values() for text in pair}
    for case in cases:
        text = fold(case.query)
        if not text or text in seen_texts or case.id in seen_ids:
            raise ValueError(f"Duplicate or invalid query: {case.id}")
        seen_ids.add(case.id)
        seen_texts.add(text)
        if case.kind != "answerable" and case.faq_id:
            raise ValueError(f"Unexpected target: {case.id}")
        choices = case.choices
        if case.kind == "ambiguous":
            if (
                not 2 <= len(choices) == len(set(choices))
                or not set(choices) <= docs.keys()
            ):
                raise ValueError(f"Invalid clarification choices: {case.id}")
        elif choices:
            raise ValueError(f"Unexpected choices: {case.id}")


def trial(*, method, **options) -> Thresholds:
    return Thresholds(
        method=method,
        vocabulary="vi-v1",
        consensus="rank-margin-v1" if method == "hybrid" else None,
        **options,
    )


def trials(version: str) -> list[Thresholds]:
    # Predefined probes, not calibrated thresholds or service defaults.
    return [
        trial(method="bm25", faq_version=version, min_score=3.0, min_gap=0.75),
        trial(method="minilm", faq_version=version, min_score=0.5, min_gap=0.05),
        trial(
            method="hybrid",
            faq_version=version,
            min_score=0.016,
            min_gap=0.0005,
            rrf_k=60,
            min_cosine=0.5,
        ),
    ]


def ordered(scores) -> tuple[Score, ...]:
    return tuple(sorted(scores, key=lambda s: (-s.score, s.code)))


def fuse(lexical, dense, k):
    return ordered(
        rrf_scores((s.code for s in lexical), ((s.code, s.score) for s in dense), k)
    )


class ValidationRun:
    """Time each method independently, including both searches for Hybrid."""

    def __init__(self, docs: dict[str, tuple[str, str]], *, encode=None):
        self.encode = encode
        self.spec = EncoderSpec.local()
        self.codes = sorted(docs)
        texts = ["\n".join(docs[code]) for code in self.codes]
        self.counts = {
            c: Counter(tokens(t)) for c, t in zip(self.codes, texts, strict=True)
        }
        for code, length in zip(self.codes, encoder.token_lengths(texts), strict=True):
            if not self.counts[code] or length > self.spec.max_sequence_length:
                raise ValueError(f"Invalid or overlong FAQ: {code}")
        self.matrix = (encode or encoder.encode)(texts)

    def lexical(self, query):
        return ordered(bm25_scores(tokens(query), self.counts, **BM25_PARAMETERS))

    def semantic(self, query: str):
        spans = query_spans(query, self.spec.max_sequence_length)
        parts = [query[start:end] for start, end in spans]
        matrix = cosine_scores((self.encode or encoder.encode)(parts), self.matrix)
        for part, row in zip(parts, matrix, strict=True):
            dense = ordered(
                Score(c, float(s)) for c, s in zip(self.codes, row, strict=True)
            )
            yield part, dense

    def rank(self, query: str, profile: Thresholds) -> list[tuple[Score, ...]]:
        query = profile.prepare_query(query)
        if profile.method == "bm25":
            return [self.lexical(query)]
        return [
            fuse(self.lexical(part), dense, profile.rrf_k)
            if profile.method == "hybrid"
            else dense
            for part, dense in self.semantic(query)
        ]

    def measure(self, case: Case, profile: Thresholds) -> dict:
        error = None
        start = time.perf_counter_ns()
        try:
            groups = self.rank(case.query, profile)
        except QueryTooLong:
            error, groups = "QUERY_TOO_LONG", []
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            error, groups = type(exc).__name__, []
        return self.assess(case, profile, groups, start=start, error=error)

    @staticmethod
    def assess(case, profile, groups, *, start=None, error=None):
        best = {}
        for group in groups:
            for hit in group:
                if hit.code not in best or hit.score > best[hit.code].score:
                    best[hit.code] = hit
        hits = ordered(best.values())
        elapsed = (time.perf_counter_ns() - start) / 1e6 if start is not None else None
        selected = list(
            dict.fromkeys(
                hit.code for group in groups for hit in profile.candidates(group)
            )
        )
        decision = ("NO_MATCH", "ANSWER", "CLARIFY")[min(len(selected), 2)]
        target_rank = next(
            (i for i, h in enumerate(hits, 1) if h.code == case.faq_id), None
        )
        return {
            "id": case.id,
            "kind": case.kind,
            "target": case.faq_id or None,
            "expected_topics": case.choices,
            "rank": target_rank,
            "top3": [asdict(hit) for hit in hits[:3]],
            "decision": "ERROR" if error else decision,
            "selected": selected,
            "error": error,
            "ms": elapsed,
        }


def summarize(rows: list[dict]) -> dict:
    answers = [r for r in rows if r["kind"] == "answerable"]
    ambiguous = [r for r in rows if r["kind"] == "ambiguous"]
    outside = [r for r in rows if r["kind"] == "out_of_scope"]
    times = sorted(r["ms"] for r in rows if r["ms"] is not None)
    return {
        "answerable": len(answers),
        "top1_correct": sum(r["rank"] == 1 for r in answers),
        "recall_at_3": sum(r["rank"] is not None and r["rank"] <= 3 for r in answers)
        / len(answers),
        "mrr": statistics.mean(1 / r["rank"] if r["rank"] else 0 for r in answers),
        "correct_answers": sum(r["selected"] == [r["target"]] for r in answers),
        "wrong_answers": sum(
            r["decision"] == "ANSWER" and r["selected"] != [r["target"]]
            for r in answers
        ),
        "ambiguous": len(ambiguous),
        "clarified": sum(r["decision"] == "CLARIFY" for r in ambiguous),
        "exact_topics": sum(
            r["decision"] == "CLARIFY"
            and set(r["selected"]) == set(r["expected_topics"])
            for r in ambiguous
        ),
        "out_of_scope": len(outside),
        "rejected": sum(r["decision"] == "NO_MATCH" for r in outside),
        "errors": sum(r["error"] is not None for r in rows),
        "decisions": {
            kind: dict(Counter(r["decision"] for r in rows if r["kind"] == kind))
            for kind in ("answerable", "ambiguous", "out_of_scope")
        },
        "p50_ms": statistics.median(times) if times else None,
        "p95_ms": times[math.ceil(len(times) * 0.95) - 1] if times else None,
    }


def evaluate(docs, cases, version, *, profiles=None):
    validate(docs, cases)
    if profiles is None:
        profiles = trials(version)
    return measure_profiles(ValidationRun(docs), cases, profiles, split="validation")


def measure_profiles(run, cases, profiles, *, split):
    results = {p.method: {"trial": p.model_dump(), "queries": []} for p in profiles}
    winners = {c.id: {} for c in cases}
    for profile in profiles:
        run.rank("Làm nóng bộ truy xuất.", profile)
    for i, case in enumerate(cases):
        # Balance execution order. Do not reuse MiniLM inference for Hybrid.
        offset = i % len(profiles)
        for profile in profiles[offset:] + profiles[:offset]:
            row = run.measure(case, profile)
            results[profile.method]["queries"].append(row)
            winners[case.id][profile.method] = (
                row["top3"][0]["code"] if row["top3"] else None
            )
    for result in results.values():
        result["metrics"] = summarize(result["queries"])
    return {
        "split": split,
        "model": run.spec.model_dump(),
        "timing": {
            "platform": platform.system(),
            "python": platform.python_version(),
            "omp_num_threads": os.getenv("OMP_NUM_THREADS"),
            "warmups_per_method": 1,
            "order": "rotating",
            "n_per_method": len(cases),
        },
        "bm25": BM25_PARAMETERS,
        "methods": results,
        "different_top1": {
            k: v for k, v in winners.items() if len(set(v.values())) > 1
        },
    }


def run_cli(evaluator, description):
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--source", type=Path, help="Approved FAQ export")
    parser.add_argument("--facility")
    parser.add_argument("--at", help="ISO 8601 time with offset")
    parser.add_argument("--validation", type=Path, default=DEMO / "validation.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.source and not (args.facility and args.at):
        parser.error("--source requires --facility and --at")
    if args.demo and (args.facility or args.at):
        parser.error("Drafts cannot certify facility or validity")
    if args.output.exists():
        parser.error("Choose a new report path")
    try:
        raw = (DEMO / "drafts.json" if args.demo else args.source).read_bytes()
        validation = args.validation.read_bytes()
        cases = TypeAdapter(list[Case]).validate_json(validation)
        docs = (
            draft_corpus(raw)
            if args.demo
            else approved_corpus(raw, args.facility, args.at)
        )
        digest = hashlib.sha256(raw).hexdigest()
        report = evaluator(docs, cases, digest)
        report.update(
            corpus="drafts" if args.demo else "approved_snapshot",
            facility=args.facility,
            at=args.at,
            corpus_sha256=digest,
            validation_sha256=hashlib.sha256(validation).hexdigest(),
            validation_status=dict(Counter(c.status for c in cases)),
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        parser.error(str(exc))
    print(f"Validation only ({report['corpus']}). Trial thresholds.")
    for method, result in report["methods"].items():
        print(method, result["metrics"])
    print(f"Report saved to {args.output}")
    return report


def main():
    run_cli(evaluate, __doc__)


if __name__ == "__main__":
    main()
