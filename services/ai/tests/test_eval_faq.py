"""Synthetic validation checks. No team queries, database or model downloads."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest

from app.ml import encoder
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25Index, FAQVersion
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import MiniLMIndex
from app.retrieval.scoring import Score
from training import calibrate_faq as calibration
from training.eval_faq import (
    Case,
    ValidationRun,
    approved_corpus,
    draft_corpus,
    evaluate,
    summarize,
    trials,
    validate,
)
from training.preview_faq import DraftPreview

NOW = datetime(2027, 1, 1, tzinfo=UTC)


def example(i):
    return Case(
        id=f"V{i}",
        query=f"Xin hỏi mục {i}",
        source="synthetic",
        status="needs_review",
        kind="answerable" if i < 48 else "ambiguous" if i < 54 else "out_of_scope",
        faq_id=f"F{i}" if i < 48 else "",
        candidate_ids="F0|F1" if 48 <= i < 54 else "",
    )


@pytest.fixture
def corpus():
    docs = {f"F{i}": (f"Vị trí {i}?", f"Dãy {i}") for i in range(48)}
    return docs, [example(i) for i in range(60)]


@pytest.fixture
def fake(monkeypatch):
    calls = []

    def encode(texts):
        calls.append(texts)
        matrix = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            matrix[i, int("1" in text)] = 1
        return matrix

    monkeypatch.setattr(encoder, "encode", encode)
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [8] * len(texts))
    return calls


def test_evaluation_isolated_inputs_and_independent_inference(fake, corpus):
    docs, cases = corpus
    result = evaluate(docs, cases, "demo")
    assert result["split"] == "validation"
    assert fake[0] == ["\n".join(docs[k]) for k in sorted(docs)]
    assert len(fake) == 1 + 2 + 2 * len(cases)
    for method in ("bm25", "minilm", "hybrid"):
        summary = result["methods"][method]
        assert [q["id"] for q in summary["queries"]] == [c.id for c in cases]
        assert summary["metrics"]["errors"] == 0
    assert result["different_top1"]
    assert "Xin hỏi mục" not in json.dumps(result, ensure_ascii=False)


def test_validation_grid_includes_probes_and_distinct_rrf_scales():
    profiles = calibration.grid("trial")
    assert len(profiles) == len(set(profiles)) == 184
    assert set(trials("trial")) <= set(profiles)
    assert Counter(p.method for p in profiles) == {
        "bm25": 20,
        "minilm": 20,
        "hybrid": 144,
    }
    for p in profiles:
        if p.method == "hybrid":
            assert p.rrf_k in calibration.RRF_K
            assert 0 < p.min_score <= 2 / (p.rrf_k + 1)


def test_vocabulary_is_query_only_and_opt_in(fake, corpus):
    docs, _ = corpus
    run = ValidationRun(docs)
    raw = "BOT ko doi lich <= 300k? Mắt, mặt, robot."
    prepared = "trợ lý không đổi lịch <= 300k? mắt, mặt, robot."
    for profile in trials("v3"):
        assert profile.prepare_query(raw) == prepared
        assert run.rank(raw, profile) == run.rank(prepared, profile)
    old = Thresholds(method="bm25", faq_version="old", min_score=1, min_gap=1)
    assert old.prepare_query(raw) == raw
    assert (
        old.model_copy(update={"vocabulary": "vi-v1"}).prepare_query(
            "Quên mat khau, không muốn dang ky"
        )
        == "quên mật khẩu, không muốn đăng ký"
    )


def test_margin_consensus_clarifies_semantic_ties_and_checks_both_leads():
    profile = trials("v3")[2]
    shared = Score("A", 2 / 61, 0.75)
    close = Score("B", 2 / 62, 0.747)
    assert profile.candidates((shared, close)) == [shared, close]
    assert profile.candidates((shared, Score("B", 2 / 62, 0.6))) == [shared]
    lead = Score("A", 1 / 61 + 1 / 63, 0.76)
    assert profile.candidates((lead, Score("B", 0.030, 0.62))) == [lead]
    assert not profile.candidates((lead, Score("B", 0.030, 0.74)))
    assert not profile.candidates((lead, Score("B", lead.score - 0.0008, 0.62)))
    assert not profile.candidates((Score("A", 0.031, 0.9), Score("B", 0.025, 0.5)))
    assert not profile.candidates((lead,))
    # A raw lead of 0.02 at k=10 is only 2.64 first-to-second steps.
    small_k = profile.model_copy(update={"rrf_k": 10})
    first = Score("A", 1 / 11 + 1 / 12, 0.7)
    assert not small_k.candidates((first, Score("B", first.score - 0.02, 0.5)))
    assert small_k.candidates((first, Score("B", first.score - 0.04, 0.5))) == [first]
    with pytest.raises(ValueError, match="Margin consensus"):
        Thresholds(**(profile.model_dump() | {"require_agreement": True}))


def test_preview_only_accepts_explicit_recent_faq_choices(fake):
    docs = {"A": ("Quầy A", "Bên trái"), "B": ("Quầy B", "Bên phải")}
    profile = Thresholds(method="bm25", faq_version="demo", min_score=0.01, min_gap=1)
    ask = DraftPreview(docs, profile)
    assert "/faq b · Quầy B" in ask("Quầy")
    assert "Hãy chọn" in ask("/faq c")
    assert ask("/FAQ B") == "[B] Bên phải"
    assert "Hãy chọn" in ask("/faq b")
    ask("Quầy")
    assert ask.select("Chọn lịch thứ hai") is None
    assert "Hãy chọn" in ask("/faq a")
    ask("Quầy")
    assert ask.select("/new") is None
    assert "Hãy chọn" in ask("/faq a")


def test_folds_are_stratified_stable_and_do_not_fit_their_own_labels(corpus):
    _, cases = corpus
    folds = calibration.fold_ids(cases)
    assert folds == calibration.fold_ids(cases[::-1])
    for i in range(6):
        assert Counter(c.kind for c in cases if folds[c.id] == i) == {
            "answerable": 8,
            "ambiguous": 1,
            "out_of_scope": 1,
        }
    # Only fold 0 favors answering. Other folds abstain under either profile.
    # If its labels leak into its own fit, fold 0 will select the permissive profile.
    baseline = trials("trial")[0]
    cautious = baseline.model_copy(update={"min_score": 7.0})
    cache = {
        ("bm25", None): [
            [(Score(c.faq_id, 5.0),)] if c.faq_id and folds[c.id] == 0 else [()]
            for c in cases
        ]
    }
    full, result = calibration.select_method([cautious, baseline], cache, cases, folds)
    assert full == baseline
    assert result["folds"][0]["trial"] == cautious.model_dump()
    assert result["out_of_fold"]["correct_answers"] == 0
    assert Counter(r["id"] for r in result["out_of_fold_queries"]) == Counter(
        c.id for c in cases
    )


def test_calibration_penalizes_unsolicited_answers_and_rejects_errors():
    metrics = {
        "correct_answers": 10,
        "wrong_answers": 1,
        "exact_topics": 2,
        "rejected": 4,
        "errors": 0,
        "mrr": 0.5,
        "recall_at_3": 0.6,
        "decisions": {"ambiguous": {"ANSWER": 2}, "out_of_scope": {"ANSWER": 1}},
    }
    assert calibration.objective(metrics)[0] == 10 + 4 + 4 - 2 * 4
    with pytest.raises(ValueError, match="failed queries"):
        calibration.objective(metrics | {"errors": 1})


def test_calibration_matches_live_rankings_and_keeps_candidate_offline(
    fake, corpus, monkeypatch
):
    docs, cases = corpus
    monkeypatch.setattr(calibration, "local_onnx", lambda: encoder.encode)
    report = calibration.calibrate(docs, cases, "demo")
    assert report["status"] == "validation_candidate_only"
    assert report["candidate"] in report["methods"]
    for name, result in report["calibration"].items():
        assert len(result["folds"]) == 6
        assert result["out_of_fold"]["p95_ms"] is None
        assert report["methods"][name]["metrics"]["p95_ms"] is not None
    for comparison in report["backend_comparison"].values():
        assert comparison["queries"] == 60
        assert comparison["changes"] == []


def test_compare_backend_detects_topic_changes_even_with_same_top_three():
    key = ("minilm", None)
    reference = {key: [[(Score("F0", 0.9), Score("F1", 0.6))]]}
    changed = {key: [[(Score("F0", 0.9), Score("F1", 0.89))]]}
    diff = calibration.compare_backend(
        reference, changed, [example(0)], [trials("x")[1]]
    )["minilm"]
    assert diff["ordered_top3_changes"] == diff["top1_changes"] == 0
    assert diff["decision_or_topic_changes"] == 1
    assert diff["changes"][0]["id"] == "V0"


@pytest.mark.parametrize(
    "problem", ["missing", "copy", "duplicate", "target", "topics", "unknown"]
)
def test_validation_rejects_leakage_or_invalid_targets(corpus, problem):
    docs, cases = corpus
    if problem == "missing":
        cases.pop()
    elif problem == "copy":
        cases[0] = cases[0].model_copy(update={"query": "VI TRI 0"})
    elif problem == "duplicate":
        cases[1] = cases[1].model_copy(update={"query": cases[0].query})
    elif problem == "target":
        cases[1] = cases[1].model_copy(update={"faq_id": "F0"})
    elif problem == "topics":
        cases[48] = cases[48].model_copy(update={"candidate_ids": "F0|F0"})
    else:
        cases[48] = cases[48].model_copy(update={"candidate_ids": "F0|F99"})
    with pytest.raises(ValueError):
        validate(docs, cases)


def test_drafts_cannot_include_queries_or_be_promoted():
    draft = {
        "id": "F",
        "status": "needs_review",
        "question": "Ở đâu?",
        "draft_answer": "Tầng một.",
        "source": "simulated",
        "draft_source": "test",
    }
    assert draft_corpus(json.dumps([draft]).encode()) == {"F": ("Ở đâu?", "Tầng một.")}
    for extra in ({"query_1": "hidden"}, {"status": "APPROVED"}):
        with pytest.raises(ValueError):
            draft_corpus(json.dumps([draft | extra]).encode())


def test_metrics_count_failures_and_separate_clarification_quality():
    rows = []
    for i, rank in enumerate([1, 3, 4, None]):
        rows.append(
            {
                "kind": "answerable",
                "rank": rank,
                "target": "F0",
                "selected": ["F0"] if i == 0 else [],
                "decision": "ANSWER" if i == 0 else "NO_MATCH",
                "error": None,
                "ms": i,
            }
        )
    rows[-1].update(decision="ERROR", error="RuntimeError")
    for selected in (["F1", "F0"], ["F0", "F2"]):
        rows.append(
            {
                "kind": "ambiguous",
                "selected": selected,
                "expected_topics": ["F0", "F1"],
                "decision": "CLARIFY",
                "error": None,
                "ms": 4,
            }
        )
    rows.append(
        {"kind": "out_of_scope", "decision": "NO_MATCH", "ms": 5, "error": None}
    )
    metrics = summarize(rows)
    assert metrics["recall_at_3"] == 0.5
    assert metrics["mrr"] == pytest.approx((1 + 1 / 3 + 1 / 4) / 4)
    assert metrics["clarified"] == 2 and metrics["exact_topics"] == 1
    assert metrics["correct_answers"] == metrics["errors"] == metrics["rejected"] == 1
    assert metrics["p50_ms"] == 3 and metrics["p95_ms"] == 5


def test_encoder_failure_is_not_a_lexical_result(fake, corpus, monkeypatch):
    docs, cases = corpus
    run = ValidationRun(docs)

    def unavailable(texts):
        raise RuntimeError("offline")

    monkeypatch.setattr(encoder, "encode", unavailable)
    for profile in trials("demo")[1:]:
        item = run.measure(cases[0], profile)
        assert item["decision"] == "ERROR" and item["error"] == "RuntimeError"
        assert item["rank"] is None and item["top3"] == []


def test_snapshot_filter_and_parity_with_retrieval(fake):
    rows = [
        FAQVersion(
            faq_code=f"F{i}",
            version_id=uuid4(),
            facility_code="A",
            question=f"Vị trí {i}?",
            answer=f"Dãy {i}",
            source_ref="simulated",
            status="APPROVED",
            approved_by=uuid4(),
            approved_at=NOW,
            valid_from=NOW,
        )
        for i in range(2)
    ]

    def snapshot(versions):
        payload = json.dumps([v.model_dump(mode="json") for v in versions]).encode()
        return approved_corpus(payload, "A", NOW.isoformat())

    excluded = [
        rows[0].model_copy(update=change)
        for change in [
            {"status": "REVOKED"},
            {"facility_code": "B"},
            {"valid_from": NOW + timedelta(days=1)},
            {"valid_from": NOW - timedelta(days=1), "valid_to": NOW},
        ]
    ]
    assert snapshot(excluded) == {}
    with pytest.raises(ValueError, match="Conflicting"):
        snapshot(rows + [rows[0]])
    run = ValidationRun(snapshot(rows))
    bm25 = BM25Index.build("v1", rows)
    dense = MiniLMIndex.build("v1", rows)
    indexes = [bm25, dense, HybridIndex(bm25, dense)]
    case = example(1)
    for index, profile in zip(indexes, trials("v1"), strict=True):
        actual = run.measure(case, profile)
        ranked = index.rank(case.query, current=rows, facility="A", at=NOW)
        assert [s["code"] for s in actual["top3"]] == [
            h.version.faq_code for h in ranked.hits
        ]
        assert [s["score"] for s in actual["top3"]] == pytest.approx(
            [h.score for h in ranked.hits]
        )
        decision = FAQSearch(index, profile).ask(
            case.query, current=rows, facility="A", at=NOW
        )
        assert actual["decision"] == decision.status
