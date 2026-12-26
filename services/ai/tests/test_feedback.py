"""Offline review and export checks using synthetic data only."""

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.db.feedback import FeedbackStore
from app.db.sessions import ChatError
from app.schemas import Feedback
from training.review_feedback import Curated, export_rows, review_view


def test_feedback_store_checks_owner_then_appends_only_changes():
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value
    owner, mid = uuid4(), uuid4()
    body = Feedback(message_id=mid, rating="HELPFUL", consent_to_review=False)
    store = FeedbackStore(engine)
    conn.scalar.return_value = None
    with pytest.raises(ChatError) as error:
        store.record(owner, body)
    assert error.value.status == 404
    assert conn.scalar.call_args.args[1]["owner"] == owner
    conn.execute.assert_not_called()
    conn.scalar.return_value = mid
    last = conn.execute.return_value.mappings.return_value.one_or_none
    last.return_value = None
    store.record(owner, body)
    assert conn.execute.call_args.args[1]["revision"] == 1
    last.return_value = {
        "revision": 1,
        "rating": "HELPFUL",
        "correction": None,
        "consent_to_review": False,
        "consent_to_train": False,
    }
    conn.execute.reset_mock()
    store.record(owner, body)
    assert conn.execute.call_count == 1
    store.record(owner, body.model_copy(update={"rating": "NOT_HELPFUL"}))
    assert conn.execute.call_args.args[1]["revision"] == 2


@pytest.fixture
def sample():
    row = {
        "feedback_id": uuid4(),
        "review_id": uuid4(),
        "decision": "APPROVED",
        "rating": "NOT_HELPFUL",
        "consent_to_review": True,
        "consent_to_train": True,
        "utterance": "Tôi tên VíDụ, số điện thoại 0900000000, hỏi lịch khám",
        "correction": "test@example.org",
        "reason": "Sửa nhãn",
        "predicted": "ASK_PRICE",
        "corrected_intent": "FIND_SLOT",
    }
    clean = Curated(
        review_id=row["review_id"],
        text="Mình muốn tìm lịch khám",
        group_id="G1",
        deidentified=True,
    )
    return row, clean


def test_only_filtered_preview_and_manually_rewritten_export(sample):
    row, clean = sample
    view = review_view(row)
    assert "lịch khám" in view["text"]
    assert (
        "0900" not in str(view)
        and "vídụ" not in str(view)
        and "example" not in str(view)
    )
    assert review_view(row | {"consent_to_review": False}) is None
    exported = export_rows([row], [clean], [{"text": "giấy tờ", "group_id": "G2"}])
    assert exported == [
        {
            "id": "FB-000001",
            "text": clean.text,
            "intent": "FIND_SLOT",
            "group_id": "G1",
            "source": "chat_feedback",
        }
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"consent_to_train": False},
        {"consent_to_review": False},
        {"decision": "REJECTED"},
        {"decision": None},
        {"review_id": uuid4()},
    ],
)
def test_stale_or_disallowed_samples_never_export(sample, change):
    row, clean = sample
    assert (
        export_rows([row | change], [clean], [{"text": "khác", "group_id": "G2"}]) == []
    )


def test_exclude_evaluation_families_and_identifiers(sample):
    row, clean = sample
    assert export_rows([row], [clean], [{"text": "khác", "group_id": "G1"}]) == []
    assert (
        export_rows(
            [row], [clean], [{"text": "minh muon tim lich kham", "group_id": "G2"}]
        )
        == []
    )
    with pytest.raises(ValueError):
        export_rows([row], [clean], [])
    with pytest.raises(ValueError):
        export_rows(
            [row],
            [clean.model_copy(update={"text": "Liên hệ 0900 000 000"})],
            [{"text": "khác", "group_id": "G2"}],
        )
