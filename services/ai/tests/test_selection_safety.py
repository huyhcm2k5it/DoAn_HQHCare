import asyncio
from uuid import uuid4

import pytest

from app.db.sessions import ChatError, Context, Snapshot
from app.dialogue.fsm import Dialogue
from app.schemas import Action, Intent, Meta, Slots, Turn
from training.eval_conversations import BASE, NOW, Source
from training.rules import predict_rule


@pytest.fixture
def cards():
    return asyncio.run(Source("ok").options(BASE, "test", NOW)).cards


def reply(cards, text, predict=predict_rule, **kwargs):
    src = Source("ok")
    fsm = Dialogue(
        predict,
        "test",
        lambda _: src,
        src.options,
        src.handoff,
        faq=src.faq,
        now=lambda: NOW,
    )
    turn = Turn(
        text=text, locale="vi-VN", request_id=uuid4(), context_version=1, **kwargs
    )
    return asyncio.run(
        fsm(Snapshot(BASE, cards), uuid4(), turn, Meta(correlationId="demo"))
    ).reply


@pytest.mark.parametrize(
    "text",
    [
        "Ko chọn lịch thứ hai",
        "Chọn lịch cho ba",
        "Hai lịch cùng giá 280k ở trên thì tôi lấy giờ muộn hơn.",
        "Mấy lịch trên có đúng một suất dưới 250k, em lấy suất đó.",
        "Đừng lấy thẻ 2",
        "K chon lich so 1",
        "Tôi chọn lịch thứ hai hay thứ ba?",
        "Chọn lịch thứ hai tuần sau",
        "Chọn lịch 2 giờ",
        "lấy lịch sớm hơn trong hai thẻ",
    ],
)
def test_not_a_position(cards, text):
    for predict in (predict_rule, lambda _: Intent.SELECT_OPTION):
        result = reply(cards, text, predict)
        assert result.action == Action.ASK_CLARIFICATION
        assert result.slots == BASE and not result.cards


@pytest.mark.parametrize(
    "text,position",
    [
        ("Chọn lịch thứ nhất", 1),
        ("Mình lấy cái đầu tiên nhé!", 1),
        ("chon lich thu hai", 2),
        ("chọn ca thứ hai vừa gợi ý", 2),
        ("Chốt suất số ba trong danh sách", 3),
        ("cái thứ hai", 2),
    ],
)
def test_clear_choice_rechecks_original_card(cards, text, position):
    card = cards[position - 1]
    result = reply(cards, text, lambda _: Intent.SELECT_OPTION)
    assert result.action == Action.HANDOFF and result.cards == [card]
    clicked = reply(cards, text, suggestion_id=card.suggestion_id)
    assert clicked.action == Action.HANDOFF and clicked.cards == [card]


def test_id_does_not_override_negation_or_position(cards):
    for text in ("không chọn lịch đầu tiên", "Chọn lịch thứ hai"):
        result = reply(cards, text, suggestion_id=cards[0].suggestion_id)
        assert result.action == Action.ASK_CLARIFICATION and not result.cards
    with pytest.raises(ChatError, match="STALE_SUGGESTION"):
        reply(cards, "Chọn lịch đầu tiên", suggestion_id=uuid4())


def test_comparison_uses_values_not_display_order(cards):
    from app.dialogue.requests import pair_choice

    cheaper = cards[1].model_copy(update={"price": cards[0].price - 1})
    for i, pair in enumerate([(cheaper, cards[0]), (cards[0], cheaper)], 1):
        assert (
            pair_choice(
                "chot phuong an re hon trong hai lich", pair
            ).values.selection_index
            == i
        )
    for pair in [cards[:2], cards[:2][::-1]]:
        assert reply(pair, "lấy lịch sớm hơn trong hai thẻ").cards == [cards[0]]
        assert (
            reply(pair, "chốt phương án rẻ hơn trong hai lịch").action
            == Action.ASK_CLARIFICATION
        )
        assert reply(pair, "lấy lịch muộn hơn trong hai thẻ").cards == [cards[1]]


@pytest.mark.parametrize(
    "text",
    [
        "Từ sảnh chính đi đến khu lấy mẫu xét nghiệm bằng đường nào?",
        "Sau khi có kết quả xét nghiệm, tôi có phải đặt lịch mới để quay lại gặp bác sĩ không?",
        "Sao chép mã đặt lịch thế nào?",
    ],
)
def test_faq_is_not_a_search_prefix(cards, text):
    result = reply(cards, text, lambda _: Intent.ASK_PROCEDURE)
    assert result.action == Action.RETRIEVE_FAQ and result.slots == BASE


@pytest.mark.parametrize(
    "text",
    [
        "Bỏ cái đó đi",
        "bo dieu kien do",
        "Đừng xóa điều kiện giờ",
        "không dưới 300k",
        "không sau 17h",
        "không dừng tìm",
    ],
)
def test_uncertain_edits_leave_the_conversation_intact(cards, text):
    def unexpected(*args):
        pytest.fail("Unclear edit reached prediction or a business service")

    state = Snapshot(
        BASE,
        cards,
        pending_suggestion=cards[0].suggestion_id,
        context=Context(phrase="khám mắt"),
    )
    fsm = Dialogue(
        unexpected, "test", unexpected, unexpected, unexpected, now=lambda: NOW
    )
    turn = Turn(text=text, locale="vi-VN", request_id=uuid4(), context_version=1)
    decision = asyncio.run(fsm(state, uuid4(), turn, Meta(correlationId="test")))
    assert decision.reply.action == Action.ASK_CLARIFICATION
    assert decision.reply.intent is None and decision.reply.slots == state.slots
    assert not decision.invalidate and not decision.reply.cards
    assert decision.pending_suggestion == state.pending_suggestion
    assert decision.context == state.context


def test_pause_is_not_reset(cards):
    paused = reply(cards, "Tạm ngưng tra lịch, đừng xóa mấy mục mình vừa lọc nha.")
    assert paused.action == Action.CANCEL and paused.slots == BASE
    reset = reply(cards, "Bỏ toàn bộ yêu cầu cũ")
    assert reset.action == Action.CANCEL and reset.slots == Slots()


@pytest.mark.parametrize(
    "text,position",
    [
        ("17:00 đi", 1),
        ("17:00", 1),
        ("17h15 nhé", 2),
        ("giờ cuối cùng nhé", 3),
        ("chọn lịch cuối", 3),
        ("cái đầu tiên", 1),
    ],
)
def test_short_choice_uses_current_cards_even_when_model_abstains(
    cards, text, position
):
    result = reply(cards, text, lambda _: None)
    assert result.action == Action.HANDOFF
    assert result.cards == [cards[position - 1]]


def test_duplicate_clock_requires_clarification(cards):
    duplicate = cards[1].model_copy(update={"start_at": cards[0].start_at})
    offered = (cards[0], duplicate, cards[2])
    result = reply(offered, "17:00", lambda _: None)
    assert result.action == Action.ASK_CLARIFICATION and not result.cards
    assert result.slots == BASE


def test_unavailable_clock_and_conflicting_click_do_not_handoff(cards):
    assert reply(cards, "22:00", lambda _: None).action == Action.ASK_CLARIFICATION
    result = reply(cards, "17:00", suggestion_id=cards[2].suggestion_id)
    assert result.action == Action.ASK_CLARIFICATION


def test_pasted_card_matches_date_doctor_and_price(cards):
    from app.nlu.slots import local_time

    card = cards[2]
    text = (
        f"{local_time(card.start_at):%d/%m/%Y %H:%M} · "
        f"{card.doctor_name} · {card.price:,} đồng"
    ).replace(",", ".")
    for line in (text, f"3. {text}"):
        result = reply(cards, line, lambda _: Intent.ASK_PRICE)
        assert result.action == Action.HANDOFF and result.cards == [card]
    for line in ("không chọn " + text, text.replace("280.000", "100.000")):
        result = reply(cards, line, lambda _: Intent.SELECT_OPTION)
        assert result.action == Action.ASK_CLARIFICATION


@pytest.mark.parametrize(
    "text", ["không chọn 17:00", "17:00 hay 17:30", "sau 17h", "17:00 đi hay thôi"]
)
def test_extra_clauses_do_not_become_time_selection(cards, text):
    assert reply(cards, text, lambda _: Intent.SELECT_OPTION).action != Action.HANDOFF
