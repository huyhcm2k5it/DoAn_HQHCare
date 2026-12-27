"""Offline FAQ retrieval checks. All approvals here belong to synthetic fixtures."""

import asyncio
import csv
import json
import math
import os
import shutil
import statistics
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from app.db.sessions import Snapshot
from app.dialogue.interrupt import information
from app.ml import encoder
from app.retrieval.adapter import FAQAdapter
from app.retrieval.chunking import query_spans
from app.retrieval.decision import FAQSearch, Thresholds
from app.retrieval.faq import BM25Index, FAQVersion, tokens
from app.retrieval.hybrid import HybridIndex
from app.retrieval.minilm import MiniLMIndex
from app.schemas import Action, Intent, Slots
from training.index_faq import build
from training.prepare_faq import ROOT, prepare

NOW = datetime(2027, 5, 20, 5, tzinfo=UTC)
DAY = timedelta(days=1)


def version(code="F1", **changes):
    data = {
        "faq_code": code,
        "version_id": uuid4(),
        "facility_code": "A",
        "question": "Quầy số mấy?",
        "answer": "Quầy bảy.",
        "source_ref": "simulated:TEST",
        "status": "APPROVED",
        "approved_by": uuid4(),
        "approved_at": NOW - 2 * DAY,
        "valid_from": NOW - DAY,
    }
    return FAQVersion.model_validate(data | changes)


def rank(index, current, query="quầy", at=NOW):
    return index.rank(query, current=current, facility="A", at=at)


@pytest.fixture
def fake_encoder(monkeypatch):
    calls = []

    def encode(texts):
        calls.append(texts)
        vectors = np.zeros((len(texts), encoder.DIMENSION), dtype=np.float32)
        for i, text in enumerate(texts):
            vectors[i, :2] = {
                "B": (0.6, 0.8),
                "C": (-1, 0),
            }.get(text.split("\n")[0], (1, 0))
        return vectors

    monkeypatch.setattr(encoder, "encode", encode)
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [5] * len(texts))
    return calls


@pytest.fixture(params=[BM25Index, MiniLMIndex])
def index_type(request, fake_encoder):
    return request.param


def test_draft_audit_keeps_evaluation_separate():
    parts = prepare(ROOT / "data/drafts")
    assert {name: len(items) for name, items in parts.items()} == {
        "drafts": 48,
        "test": 96,
        "validation": 60,
    }
    for item in parts["drafts"]:
        assert item["status"] == "needs_review"
        assert not {"query_1", "query_2", "query", "candidate_ids"} & item.keys()
    for items in parts.values():
        with pytest.raises(ValidationError):
            FAQVersion.model_validate(items[0])


def test_reject_validation_query_copied_from_test(tmp_path):
    drafts = tmp_path / "drafts"
    for name in (
        "faq.csv",
        "quan/faq.csv",
        "hung/faq.csv",
        "hung/faq_test.csv",
        "hung/faq_validation.csv",
    ):
        (drafts / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "data/drafts" / name, drafts / name)
    parts = prepare(drafts)
    path = drafts / "hung/faq_validation.csv"
    rows = parts["validation"]
    rows[0]["query"] = parts["test"][0]["query"]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Duplicate text"):
        prepare(drafts)


@pytest.mark.parametrize("field", ["query", "query_1", "query_2", "candidate_ids"])
def test_reject_evaluation_fields_even_in_approved_input(field):
    with pytest.raises(ValidationError):
        version(**{field: "held-out text"})


@pytest.mark.parametrize(
    "changes",
    [
        {"approved_at": None},
        {"approved_by": None},
        {"source_ref": "  "},
        {"answer": " "},
        {"valid_from": NOW.replace(tzinfo=None)},
        {"valid_from": NOW, "valid_to": NOW},
    ],
)
def test_invalid_publication_metadata(changes):
    with pytest.raises(ValidationError):
        version(**changes)


def test_vietnamese_tokens_follow_shared_normalization():
    assert tokens("  KO  chọn  lịch <= 300k, không > 2  ") == (
        "ko",
        "chọn",
        "lịch",
        "<=",
        "300k",
        "không",
        ">",
        "2",
    )
    assert tokens("má") != tokens("ma")


def test_build_load_and_reject_overwrite(tmp_path, index_type):
    current = version()
    future = version("F2", valid_from=NOW + DAY)
    rows = [
        current,
        future,
        version("F3", status="REVOKED"),
        version("F4", status="DRAFT", approved_at=None, approved_by=None),
    ]
    source, target = tmp_path / "approved.json", tmp_path / "candidate.json"
    source.write_text(
        json.dumps([r.model_dump(mode="json") for r in rows]), encoding="utf-8"
    )
    options = {} if index_type is BM25Index else {"method": "minilm"}
    built = build(source, target, "v1", **options)
    assert [d.version_id for d in built.documents] == [
        current.version_id,
        future.version_id,
    ]
    assert index_type.load(target.read_bytes(), expected_version="v1") == built
    with pytest.raises(ValueError, match="mismatch"):
        index_type.load(target.read_bytes(), expected_version="v2")
    with pytest.raises(FileExistsError):
        build(source, target, "v2", **options)
    assert index_type.load(target.read_bytes(), expected_version="v1") == built


def test_no_index_with_only_drafts_or_repeated_version(index_type):
    with pytest.raises(ValidationError):
        index_type.build(
            "v1", [version(status="DRAFT", approved_at=None, approved_by=None)]
        )
    item = version()
    with pytest.raises(ValidationError, match="Duplicate"):
        index_type.build("v1", [item, item])


def test_bm25_term_frequency_length_and_ties():
    # Both eligible documents have five tokens. The first has two occurrences.
    first = version()
    second = version("F2", answer="Số bảy.")
    index = BM25Index.build("v1", [second, first])
    result = rank(index, [second, first], "QUẦY quầy")
    assert result.status == "RANKED"
    assert [h.version for h in result.hits] == [first, second]
    idf = math.log1p(0.5 / 2.5)
    assert result.hits[0].score == pytest.approx(idf * 2.2 * 2 / 3.2)
    assert result.hits[1].score == pytest.approx(idf)
    assert result.hits[0].version.source_ref == first.source_ref
    third = version("F3")
    long = version("F4", answer="Quầy bảy ở dãy nhà phía sau.")
    rows = [long, third, first]
    result = rank(BM25Index.build("v2", rows), rows)
    assert [h.version.faq_code for h in result.hits] == ["F1", "F3", "F4"]


def test_only_eligible_versions_affect_scores(index_type):
    valid = version()
    excluded = [
        version("F2", facility_code="B"),
        version("F3", valid_from=NOW + DAY),
        version("F4", valid_to=NOW),
        version("F5", approved_at=NOW + DAY),
        version("F6", status="REVOKED"),
        version("F7", status="DRAFT", approved_at=None, approved_by=None),
    ]
    rows = excluded + [valid]
    assert rank(index_type.build("v1", rows), rows) == rank(
        index_type.build("v1", [valid]), [valid]
    )


def test_switch_at_boundary_then_revoke_without_reactivating_old_answer(index_type):
    old = version()
    new = version(valid_from=NOW, answer="Quầy tám.")
    index = index_type.build("v1", [old, new])
    # The source closed the old interval after the index was built.
    closed = old.model_copy(update={"valid_to": NOW})
    rows = [closed, new]
    assert (
        rank(index, rows, at=NOW - timedelta(microseconds=1)).hits[0].version == closed
    )
    assert rank(index, rows, at=NOW).hits[0].version == new
    assert rank(index, rows, at=NOW + DAY).hits[0].version == new
    revoked = new.model_copy(update={"status": "REVOKED"})
    assert rank(index, [closed, revoked]).status == "NO_MATCH"
    assert rank(index_type.build("old", [old]), rows).status == "DATA_UNAVAILABLE"


def test_loaded_index_ranks_vietnamese_question_at_end_of_long_message():
    first = version()
    second = version("F2", question="Phòng lấy mẫu nằm đâu?", answer="Tầng một.")
    index = BM25Index.build("v1", [first, second])
    loaded = BM25Index.load(index.model_dump_json().encode(), expected_version="v1")
    query = "Chào bạn. " * 180 + "Tôi cần tìm phòng lấy mẫu."
    result = rank(loaded, [first, second], query)
    assert [hit.version.faq_code for hit in result.hits] == ["F2"]
    assert result.hits[0].version.answer == second.answer
    assert loaded.model_dump_json() == index.model_dump_json()


def test_no_fallback_to_stale_partial_or_conflicting_snapshot(index_type):
    one, two = version(), version()
    index = index_type.build("v1", [one, two])
    for source in (
        None,
        [one, two],
        [one, version("NEW")],
        [one.model_copy(update={"answer": "Changed"})],
    ):
        result = rank(index, source)
        assert result.status == "DATA_UNAVAILABLE" and not result.hits
    assert rank(index, []).status == "NO_MATCH"
    if index_type is BM25Index:
        assert rank(index, [one], "bóng đá").status == "NO_MATCH"
    assert rank(index, [one], "  ?! ").status == "NO_MATCH"
    with pytest.raises(ValueError):
        rank(index, [one], at=NOW.replace(tzinfo=None))


def test_minilm_cosine_and_batch_order(fake_encoder):
    rows = [
        version("F4", question="A"),
        version("F3", question="C"),
        version("F2", question="B"),
        version("F1", question="A"),
    ]
    index = MiniLMIndex.build(
        "v1", [*rows, version(status="DRAFT"), version(status="REVOKED")]
    )
    assert fake_encoder == [[v.search_text for v in reversed(rows)]]
    loaded = MiniLMIndex.load(index.model_dump_json().encode(), expected_version="v1")
    result = rank(loaded, iter(rows))
    assert result.status == "RANKED"
    assert [h.version.faq_code for h in result.hits] == ["F1", "F4", "F2", "F3"]
    assert [h.score for h in result.hits] == pytest.approx([1, 1, 0.6, -1])
    assert fake_encoder[1:] == [["quầy"]]


@pytest.mark.parametrize(
    "problem", ["revision", "preprocessing", "size", "nan", "norm"]
)
def test_reject_incompatible_minilm_index(fake_encoder, problem):
    data = MiniLMIndex.build("v1", [version()]).model_dump(mode="json")
    vector = data["documents"][0]["embedding"]
    if problem == "revision":
        data["model"]["revision"] = "another-model"
    elif problem == "preprocessing":
        data["preprocessing"] = "drop-accents"
    elif problem == "size":
        vector.pop()
    elif problem == "nan":
        vector[0] = float("nan")
    else:
        vector[0] = 0.5
    with pytest.raises(ValidationError):
        MiniLMIndex.load(json.dumps(data).encode(), expected_version="v1")


def test_encoder_failure_is_separate_from_source_failure(fake_encoder, monkeypatch):
    row = version()
    index = MiniLMIndex.build("v1", [row])
    attempted = []

    def unavailable(texts):
        attempted.append(texts)
        raise FileNotFoundError("Missing weights")

    monkeypatch.setattr(encoder, "token_lengths", unavailable)
    assert rank(index, None).status == "DATA_UNAVAILABLE"
    assert rank(index, [row, version("NEW")]).status == "DATA_UNAVAILABLE"
    assert rank(index, []).status == "NO_MATCH"
    assert rank(index, [row], "?!").status == "NO_MATCH"
    assert not attempted
    result = rank(index, [row])
    assert result.status == "ENCODER_UNAVAILABLE" and not result.hits
    assert attempted == [["quầy"]]


def test_minilm_will_not_index_truncated_content(fake_encoder, monkeypatch):
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [129])
    with pytest.raises(ValueError, match="F1 exceeds"):
        MiniLMIndex.build("v1", [version()])
    assert not fake_encoder


def hybrid(rows, **options):
    return HybridIndex(
        BM25Index.build("v1", rows), MiniLMIndex.build("v1", rows), **options
    )


@pytest.mark.parametrize("k", [5, 60])
def test_hybrid_consensus_beats_both_individual_winners(fake_encoder, k):
    # BM25 ranks F1, F2. MiniLM ranks F3, F2, F4, F1.
    rows = [
        version("F1", question="C", answer="Quầy quầy"),
        version("F2", question="B", answer="Quầy bảy"),
        version("F3", question="A", answer="Tầng hai"),
        version("F4", question="B", answer="Tầng ba"),
    ]
    index = hybrid(rows, k=k)
    result = rank(index, reversed(rows))
    assert result.status == "RANKED"
    assert [h.version.faq_code for h in result.hits] == ["F2", "F1", "F3", "F4"]
    assert [h.score for h in result.hits] == pytest.approx(
        [2 / (k + 2), 1 / (k + 1) + 1 / (k + 4), 1 / (k + 1), 1 / (k + 3)]
    )
    assert fake_encoder[1:] == [["quầy"]]


def test_hybrid_tie_and_no_lexical_match(fake_encoder):
    first = version("F1", question="B", answer="Quầy quầy")
    second = version("F2", question="A", answer="Quầy bảy")
    rows = [second, first]
    index = hybrid(rows)
    tied = rank(index, rows)
    assert [h.version for h in tied.hits] == [first, second]
    assert tied.hits[0].score == tied.hits[1].score
    semantic_only = rank(index, rows, "đăng ký")
    assert [h.version for h in semantic_only.hits] == rows
    assert [h.score for h in semantic_only.hits] == pytest.approx([1 / 61, 1 / 62])


@pytest.mark.parametrize("k", [0, -1, 1.5, True])
def test_hybrid_rejects_invalid_k(fake_encoder, k):
    with pytest.raises(ValueError, match="RRF k"):
        hybrid([version()], k=k)


def test_hybrid_checks_release_and_content_even_for_scheduled_versions(fake_encoder):
    row, future = version(), version("F2", valid_from=NOW + DAY)
    lexical = BM25Index.build("v1", [row, future])
    with pytest.raises(ValueError, match="release mismatch"):
        HybridIndex(lexical, MiniLMIndex.build("v2", [row, future]))
    for different in (
        [row],
        [row, future.model_copy(update={"answer": "Sảnh mới."})],
        [row, future.model_copy(update={"version_id": uuid4()})],
    ):
        with pytest.raises(ValueError, match="contents mismatch"):
            HybridIndex(lexical, MiniLMIndex.build("v1", different))


def test_hybrid_uses_live_versions_before_fusion(fake_encoder):
    old, new = version(valid_to=NOW), version(valid_from=NOW, answer="Quầy tám.")
    other = version("F2", facility_code="B")
    rows = [old, new, other]
    index = hybrid(rows)
    assert rank(index, rows, at=NOW - DAY).hits[0].version == old
    result = rank(index, rows)
    assert [h.version for h in result.hits] == [new]
    assert result.hits[0].score == pytest.approx(2 / 61)
    revoked = new.model_copy(update={"status": "REVOKED"})
    assert rank(index, [old, revoked, other]).status == "NO_MATCH"
    assert rank(index, rows, "?!").status == "NO_MATCH"


def test_hybrid_never_substitutes_bm25_on_error(fake_encoder, monkeypatch):
    rows = [version()]
    index = hybrid(rows)
    for source in (None, [*rows, version("NEW")], [*rows, version()]):
        result = rank(index, source)
        assert result.status == "DATA_UNAVAILABLE" and not result.hits
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [129])
    result = rank(index, rows)
    assert result.status == "QUERY_TOO_LONG" and not result.hits
    assert len(fake_encoder) == 1  # Only the index build.

    def unavailable(texts):
        raise RuntimeError("Model unavailable")

    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [5])
    monkeypatch.setattr(encoder, "encode", unavailable)
    result = rank(index, rows)
    assert result.status == "ENCODER_UNAVAILABLE" and not result.hits


def profile(method="bm25", **changes):
    # Synthetic thresholds only. Never use these to answer production queries.
    settings = {
        "method": method,
        "faq_version": "v1",
        "min_score": 0.1,
        "min_gap": 0.05,
    }
    return Thresholds(**(settings | changes))


@pytest.fixture
def desks():
    return [
        version("F1", question="Quầy thu phí ở đâu?", answer="Sảnh đông."),
        version("F2", question="Quầy tiếp đón ở đâu?", answer="Sảnh tây."),
        version("F3", question="Mật khẩu bị mất?", answer="Dùng email."),
    ]


def test_decision_clarifies_then_answers_only_a_pending_topic(desks):
    search = FAQSearch(BM25Index.build("v1", desks), profile())
    args = {"facility": "A", "at": NOW, "current": desks}
    result = search.ask("quầy", **args)
    assert result.status == "CLARIFY" and result.answer is None
    assert [topic.faq_code for topic in result.pending.topics] == ["F1", "F2"]
    for row in desks[:2]:
        assert row.question in result.question
        assert row.answer not in result.question
    assert desks[2].question not in result.question
    follow = search.ask("thu phí", pending=result.pending, **args)
    assert follow.status == "ANSWER" and follow.answer == desks[0]
    assert follow.answer.source_ref == "simulated:TEST"
    assert follow.pending is None and follow.question is None
    assert search.ask("mật khẩu", pending=result.pending, **args).status == "NO_MATCH"
    assert search.ask("mật khẩu", **args).answer == desks[2]


def test_decision_revalidates_context_on_each_turn(desks):
    first, second, _ = desks
    replacement = version("F1", valid_from=NOW + DAY, answer="Cổng mới.")
    search = FAQSearch(BM25Index.build("v1", [*desks, replacement]), profile())
    pending = search.ask("quầy", current=iter(desks), facility="A", at=NOW).pending
    closed = first.model_copy(update={"valid_to": NOW + DAY})
    for rows in (
        [second],
        [first.model_copy(update={"status": "REVOKED"}), second],
        [closed, second, replacement],
    ):
        result = search.ask(
            "quầy", facility="A", at=NOW + DAY, current=iter(rows), pending=pending
        )
        assert result.status == "NO_MATCH" and result.answer is None
    newer = FAQSearch(BM25Index.build("v2", desks), profile(faq_version="v2"))
    assert (
        newer.ask(
            "thu phí", facility="A", at=NOW, current=desks, pending=pending
        ).status
        == "NO_MATCH"
    )


def test_decision_distinguishes_missing_evidence_from_failure(desks):
    search = FAQSearch(BM25Index.build("v1", desks), profile())
    for source, expected in [
        (None, "DATA_UNAVAILABLE"),
        ([*desks, version("missing")], "DATA_UNAVAILABLE"),
        ([], "NO_MATCH"),
        (desks, "NO_MATCH"),
    ]:
        result = search.ask("bóng đá", current=source, facility="A", at=NOW)
        assert result.status == expected
        assert result.answer is result.pending is result.question is None


def test_decision_requires_score_and_separation(fake_encoder):
    rows = [version(question="A"), version("F2", question="B")]
    index = MiniLMIndex.build("v1", rows)
    args = {"facility": "A", "at": NOW, "current": rows}
    for floor, gap, expected in [
        (1.0, 0.3, "ANSWER"),
        (0.5, 0.5, "CLARIFY"),
        (0.9, 0.5, "NO_MATCH"),
    ]:
        search = FAQSearch(index, profile("minilm", min_score=floor, min_gap=gap))
        assert search.ask("A", **args).status == expected
    single = FAQSearch(
        MiniLMIndex.build("v1", rows[1:]), profile("minilm", min_score=0.8)
    )
    assert single.ask("A", **(args | {"current": rows[1:]})).status == "NO_MATCH"


def test_decision_hybrid_does_not_trust_rank_alone(fake_encoder, monkeypatch):
    rows = [version(question="A")]
    search = FAQSearch(
        hybrid(rows),
        profile("hybrid", min_score=0.01, min_gap=0.001, rrf_k=60, min_cosine=0.8),
    )
    args = {"current": rows, "facility": "A", "at": NOW}
    # Neither query overlaps the document. Both have RRF score 1/61.
    assert search.ask("X", **args).status == "ANSWER"
    assert search.ask("C", **args).status == "NO_MATCH"
    monkeypatch.setattr(encoder, "token_lengths", lambda texts: [129])
    assert search.ask("quầy", **args).status == "QUERY_TOO_LONG"

    def fail(texts):
        raise RuntimeError

    monkeypatch.setattr(encoder, "token_lengths", fail)
    assert search.ask("quầy", **args).status == "ENCODER_UNAVAILABLE"


def test_decision_rejects_mismatched_thresholds(fake_encoder, desks):
    lexical = BM25Index.build("v1", desks)
    with pytest.raises(TypeError, match="method mismatch"):
        FAQSearch(lexical, profile("minilm"))
    for config in [
        profile(faq_version="v2"),
        profile(min_cosine=0.3),
        profile(min_score=-1),
    ]:
        with pytest.raises(ValueError):
            FAQSearch(lexical, config)
    for k, cosine in [(None, 0.5), (5, 0.5), (60, None)]:
        with pytest.raises(ValueError):
            FAQSearch(
                hybrid(desks),
                profile("hybrid", min_score=0.01, rrf_k=k, min_cosine=cosine),
            )
    with pytest.raises(ValidationError):
        profile(min_gap=0)
    with pytest.raises(ValidationError):
        profile(min_score=float("nan"))


@pytest.mark.parametrize("method", ["minilm", "hybrid"])
def test_live_fallback_requires_verified_independent_flow_and_current_source(
    fake_encoder, monkeypatch, caplog, method
):
    start = datetime(2000, 1, 1, tzinfo=UTC)
    rows = [version(valid_from=start, approved_at=start)]
    source = rows

    async def read(facility, cid):
        return iter(source) if source is not None else None

    index = hybrid(rows)
    search = (
        FAQSearch(index.minilm, profile("minilm"))
        if method == "minilm"
        else FAQSearch(
            index,
            profile("hybrid", min_score=0.01, min_gap=0.001, rrf_k=60, min_cosine=0.8),
        )
    )
    fallback = FAQSearch(index.bm25, profile(min_score=0.01))

    def fail(texts):
        raise RuntimeError

    monkeypatch.setattr(encoder, "token_lengths", fail)
    for verified, independent in [(False, False), (True, False), (False, True)]:
        adapter = FAQAdapter(search, "A", read, fallback, verified, independent)
        assert asyncio.run(adapter.lookup("quầy", "c")).status == "ENCODER_UNAVAILABLE"
    adapter = FAQAdapter(search, "A", read, fallback, True, True)
    assert asyncio.run(adapter.lookup("quầy", "c")).answer == rows[0]
    assert "method=bm25 reason=ENCODER_UNAVAILABLE" in caplog.text
    assert asyncio.run(adapter.lookup("xa lạ", "c")).status == "NO_MATCH"
    caplog.clear()
    source = [rows[0].model_copy(update={"status": "REVOKED"})]
    assert asyncio.run(adapter.lookup("quầy", "c")).status == "NO_MATCH"
    source = None
    assert asyncio.run(adapter.lookup("quầy", "c")).status == "DATA_UNAVAILABLE"
    assert not caplog.records
    with pytest.raises(ValueError, match="contents mismatch"):
        FAQAdapter(
            search, "A", read, FAQSearch(BM25Index.build("v1", [version()]), profile())
        )


def test_faq_interrupt_keeps_search_slots_and_reads_fresh_source(desks):
    # The adapter uses the actual UTC clock, unlike the deterministic rank tests.
    start = datetime(2000, 1, 1, tzinfo=UTC)
    rows = [
        row.model_copy(update={"valid_from": start, "approved_at": start})
        for row in desks
    ]
    calls = []

    async def read(facility, cid):
        calls.append((facility, cid))
        return iter(rows) if rows else None

    adapter = FAQAdapter(FAQSearch(BM25Index.build("v1", rows), profile()), "A", read)
    slots = Slots(
        specialty="Mắt",
        service_id=uuid4(),
        date=NOW.date(),
        time_after={"operator": ">", "value": "17:00"},
        max_price={"operator": "<", "value": 300000},
        priority="earliest",
    )
    before = slots.model_dump()
    message, action, pending = asyncio.run(
        information(
            SimpleNamespace(faq=adapter),
            Snapshot(slots),
            "thu phí",
            Intent.ASK_LOCATION,
            "cid1",
            NOW,
        )
    )
    assert action == Action.RETRIEVE_FAQ and pending is None
    assert (
        rows[0].answer in message and rows[0].source_ref in message and "F1" in message
    )
    prompt = asyncio.run(adapter("quầy", Intent.ASK_LOCATION, slots, "cid2"))
    assert rows[0].question in prompt and rows[1].question in prompt
    rows[0] = rows[0].model_copy(update={"status": "REVOKED"})
    assert asyncio.run(adapter("thu phí", Intent.ASK_LOCATION, slots, "cid3")) is None
    rows.clear()
    with pytest.raises(ConnectionError, match="DATA_UNAVAILABLE"):
        asyncio.run(adapter("thu phí", Intent.ASK_LOCATION, slots, "cid4"))
    assert slots.model_dump() == before
    assert calls == [("A", f"cid{i}") for i in range(1, 5)]


@pytest.fixture
def word_tokenizer(monkeypatch):
    def lengths(texts):
        return [len(text.split()) + 2 for text in texts]

    monkeypatch.setattr(encoder, "token_lengths", lengths)
    return lengths


def test_chunking_preserves_sentences_and_text(word_tokenizer):
    text = "Xin chào.  Mình muốn hỏi.\nQuầy ở đâu?"
    assert query_spans(text, 10) == [(0, len(text))]
    spans = query_spans(text, 7)
    assert [text[a:b] for a, b in spans] == [
        "Xin chào.  Mình muốn hỏi.\n",
        "Quầy ở đâu?",
    ]


@pytest.mark.parametrize("cue", ["không", "ko", "ĐỪNG", "chưa"])
def test_chunking_negation_at_boundary(word_tokenizer, cue):
    text = "xin chào cho tôi hỏi " + cue + " muốn chọn lịch cũ"
    spans = query_spans(text, 8)
    pieces = [text[a:b] for a, b in spans]
    assert "".join(pieces) == text
    assert max(word_tokenizer(pieces)) <= 8
    assert pieces[-1] == cue + " muốn chọn lịch cũ"


def test_chunking_unspaced_input_and_combining_marks(monkeypatch):
    monkeypatch.setattr(
        encoder, "token_lengths", lambda texts: [len(t) + 2 for t in texts]
    )
    text = "1234a\u0301bcdefghijk"
    parts = [text[a:b] for a, b in query_spans(text, 7)]
    assert "".join(parts) == text
    assert all(0 < len(part) <= 5 for part in parts)
    assert any("a\u0301" in part for part in parts)


@pytest.mark.parametrize("method", ["minilm", "hybrid"])
def test_chunking_combines_evidence_per_topic(
    fake_encoder, word_tokenizer, monkeypatch, method
):
    rows = [
        version("F1", question="A", answer="Quầy thu phí."),
        version("F2", question="C", answer="Bãi đỗ xe."),
    ]
    if method == "hybrid":
        index = hybrid(rows)
        limits = profile(
            method, min_score=0.01, min_gap=0.0001, rrf_k=60, min_cosine=0.7
        )
    else:
        index = MiniLMIndex.build("v1", rows)
        limits = profile(method, min_score=0.7, min_gap=0.05)

    calls = []

    def encode(texts):
        calls.append(texts)
        vectors = np.zeros((len(texts), encoder.DIMENSION), dtype=np.float32)
        for i, text in enumerate(texts):
            if "phí" in text:
                vectors[i, :2] = [1, 0]
            elif "xe" in text:
                vectors[i, :2] = [-0.8, 0.6]
            else:
                vectors[i, :2] = [0, 1]
        return vectors

    monkeypatch.setattr(encoder, "encode", encode)
    intro = "Chào bạn. " * 80
    first, last = "Quầy thu phí ở đâu?", "Gửi xe ở đâu?"
    text = first + " " + intro + last
    result = rank(index, iter(rows), text)
    assert len(calls) == 1
    assert calls[0] == [text[c.start : c.end] for c in result.chunks]
    assert "".join(calls[0]) == text and max(word_tokenizer(calls[0])) <= 128
    assert calls[0][0].strip() == first and calls[0][-1] == last
    assert {h.version.faq_code for h in result.hits} == {"F1", "F2"}
    assert len(result.hits) == 2
    if method == "hybrid":
        # Neither FAQ has a lexical match in the introductory chunk.
        assert result.chunks[1].hits[0].score == pytest.approx(1 / 61)
    search = FAQSearch(index, limits)
    args = {"facility": "A", "current": rows, "at": NOW}
    multiple = search.ask(text, **args)
    assert multiple.status == "CLARIFY"
    assert [t.faq_code for t in multiple.pending.topics] == ["F1", "F2"]
    assert search.ask(last, pending=multiple.pending, **args).answer == rows[1]
    assert search.ask(intro + last, **args).answer == rows[1]
    assert search.ask(first + " " + intro + first, **args).answer == rows[0]
    assert search.ask(intro, **args).status == "NO_MATCH"

    async def read(facility, cid):
        start = datetime(2000, 1, 1, tzinfo=UTC)
        return [
            row.model_copy(update={"approved_at": start, "valid_from": start})
            for row in rows
        ]

    slots = Slots(
        specialty="Mắt",
        date=NOW.date(),
        service_id=uuid4(),
        time_after={"operator": ">", "value": "17:00"},
        max_price={"operator": "<", "value": 300000},
        priority="earliest",
    )
    before = slots.model_dump()
    adapter = FAQAdapter(search, "A", read)
    prompt = asyncio.run(adapter(text, Intent.ASK_LOCATION, slots, "cid"))
    assert prompt == multiple.question
    assert slots.model_dump() == before


@pytest.mark.skipif(
    os.getenv("AI_TEST_REAL_ENCODER") != "1", reason="Requires local MiniLM weights"
)
def test_real_minilm_paraphrase_and_token_limit():
    parking = version(
        question="Bãi đỗ xe đạp nằm ở đâu?", answer="Nhà xe ở sau cổng phía tây."
    )
    password = version(
        "F2",
        question="Quên mật khẩu tài khoản thì làm gì?",
        answer="Yêu cầu đặt lại mật khẩu qua email.",
    )
    rows = [password, parking]
    index = MiniLMIndex.build("synthetic", rows)
    loaded = MiniLMIndex.load(
        index.model_dump_json().encode(), expected_version="synthetic"
    )
    lexical = BM25Index.build("synthetic", rows)
    combined = HybridIndex(lexical, loaded)
    # A self-match tests the decision path, without tuning on paraphrases.
    search = FAQSearch(
        loaded, profile("minilm", faq_version="synthetic", min_score=0.99)
    )
    answer = search.ask(parking.search_text, facility="A", at=NOW, current=rows)
    assert answer.status == "ANSWER" and answer.answer == parking
    for query, expected in [
        ("Tôi có thể gửi xe đạp chỗ nào?", parking),
        ("Tôi không nhớ mật khẩu đăng nhập nữa.", password),
    ]:
        for method in (loaded, combined):
            result = rank(method, rows, query)
            assert result.hits[0].version == expected
            assert result.hits[0].score > result.hits[1].score
    limit = loaded.model.max_sequence_length
    # Count the special tokens with the actual tokenizer.
    overhead, single = encoder.token_lengths(["", "xe"])
    assert single == overhead + 1
    boundary = "xe " * (limit - overhead)
    assert encoder.token_lengths([boundary, boundary + "xe"]) == [limit, limit + 1]
    assert rank(loaded, rows, boundary).status == "RANKED"
    over = rank(loaded, rows, boundary + "xe")
    assert over.status == "RANKED" and len(over.chunks) == 2
    for text in (
        boundary + "xe",
        "á" * 500,
        "xe " * 125 + "không muốn chọn lịch này",
        "Chào bạn. " * 100 + "Tôi có thể gửi xe đạp chỗ nào?",
    ):
        parts = [text[a:b] for a, b in query_spans(text, limit)]
        assert "".join(parts) == text
        assert max(encoder.token_lengths(parts)) <= limit
        if "không" in text:
            assert "không muốn chọn lịch này" in parts[-1]
    for method in (loaded, combined):
        long = rank(method, rows, "Chào bạn. " * 100 + "Tôi có thể gửi xe đạp chỗ nào?")
        assert long.hits[0].version == parking
        assert len(long.hits) == len(rows)


@pytest.mark.skipif(
    os.getenv("AI_BENCHMARK_FAQ_CHUNKS") != "1",
    reason="Opt-in local MiniLM chunk latency measurement",
)
def test_chunk_latency(desks):
    """Compare warm retrieval costs, independent of FAQ quality or API timing."""
    index = MiniLMIndex.build("synthetic", desks)
    for count in (1, 2, 4):
        query = "xe " * (126 * count)
        for _ in range(3):
            assert len(rank(index, desks, query).chunks) == count
        elapsed = []
        for _ in range(20):
            start = time.perf_counter_ns()
            result = rank(index, desks, query)
            elapsed.append((time.perf_counter_ns() - start) / 1e6)
            assert result.status == "RANKED" and len(result.chunks) == count
        print(
            f"chunks={count} p50={statistics.median(elapsed):.2f}ms "
            f"p95={sorted(elapsed)[18]:.2f}ms"
        )
