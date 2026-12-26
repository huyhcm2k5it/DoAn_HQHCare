from datetime import datetime, timedelta
from uuid import UUID

from app.reco.filters import Candidate, FilterResult, matches_price, matches_time
from app.reco.rank import rank
from app.response.templates import explain_slot, slot_explanations
from app.schemas import Slots

START = datetime.fromisoformat("2027-05-21T17:00:00+07:00")


def suggestions(**changes):
    slots = Slots(
        date=START.date(),
        time_after={"operator": ">", "value": "17:00"},
        priority="earliest",
        **changes,
    )
    rows = []
    for i, (minutes, price) in enumerate(
        [(0, 280000), (15, 300000), (30, 280000), (60, 250000)], 1
    ):
        when = START + timedelta(minutes=minutes)
        if matches_time(when, slots) and matches_price(price, slots):
            rows.append(
                Candidate(
                    UUID(int=i),
                    when,
                    UUID(int=5),
                    UUID(int=i + 5),
                    f"BS {i}",
                    UUID(int=10),
                    price,
                )
            )
    return rank(FilterResult(tuple(rows), False), slots, "HQH").cards


def test_explanations_follow_price_filter_and_current_order():
    before = suggestions(max_price={"operator": "<", "value": 300000})
    after = suggestions()
    assert [line[:5] for line in slot_explanations(before)] == ["17:30", "18:00"]
    assert [line[:5] for line in slot_explanations(after)] == [
        "17:15",
        "17:30",
        "18:00",
    ]
    reason = after[0].reason
    answer = explain_slot("Vì sao chọn giờ 17:15?", after, START)
    assert all(
        part in answer
        for part in (
            reason,
            "17:15",
            "BS 2",
            "15 phút",
            "20.000",
            "300.000 đồng",
            "HQH",
            "CA-003+AP-004",
            "Chưa giữ chỗ",
        )
    )
    assert after[0].reason == reason
    second = explain_slot("Giải thích thẻ thứ hai", after, START)
    assert "17:30" in second and "280.000 đồng" in second


def test_ambiguous_or_missing_cards_prompt_instead_of_guessing():
    cards = suggestions()
    for query in ("Vì sao chọn giờ này?", "17:15 hay 17:30?", "Vì sao 19:00?"):
        assert "thẻ thứ mấy" in explain_slot(query, cards, START)
    assert "kiểm tra lại" in explain_slot("Vì sao?", [], START)
