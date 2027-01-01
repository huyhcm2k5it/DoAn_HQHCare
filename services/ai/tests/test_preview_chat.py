"""Check the interactive demo using the actual dialogue and appointment filters."""

from datetime import datetime

import pytest

from app.nlu.service_phrase import wants_search
from app.nlu.slots import VIETNAM
from app.nlu.specialty import Specialty
from app.schemas import Action, Intent
from training.preview_chat import DemoSource, PreviewChat

NOW = datetime(2027, 5, 20, 12, tzinfo=VIETNAM)


@pytest.mark.parametrize(
    "question",
    [
        "tôi muốn khám mắt giá bao nhiêu?",
        "mình muốn khám mắt cần giấy tờ gì?",
        "em cần khám mắt ở đâu?",
    ],
)
def test_booking_desire_does_not_override_information_questions(question):
    assert not wants_search(question)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def browser():
    return PreviewChat(DemoSource(NOW), lambda _: "FAQ", proactive=True)


@pytest.mark.anyio
async def test_expanded_specialty_location_question_preserves_cards(browser):
    from app.nlu.specialty import Specialty

    browser.process.specialty = Specialty(expanded=True, classifier=lambda _: "MAT")
    await browser.send("Tìm lịch khám mắt")
    cards = browser.state.cards
    reply = await browser.send("Quầy thu ngân nằm ở đâu?")
    assert reply.action == Action.RETRIEVE_FAQ
    assert browser.state.cards == cards
    assert (await browser.send("giờ cuối cùng nhé")).action == Action.HANDOFF


@pytest.mark.anyio
async def test_api_browser_persists_pages_and_does_not_share_sessions():
    from dataclasses import replace

    from app.db.sessions import Context
    from app.dialogue.browsing import BrowsingDialogue

    source = DemoSource(NOW)
    first = PreviewChat(source, lambda _: "FAQ")
    shared = BrowsingDialogue(first.process, lambda _: source, "Cơ sở mô phỏng")
    first.process = shared
    second = PreviewChat(source, lambda _: "FAQ")
    second.process = shared
    reply = await first.send("tôi muốn khám mắt")
    assert reply.cards and reply.slots.date == source.days[0]
    original = first.state.cards
    reply = await first.send("còn lịch nữa không?")
    assert reply.cards and not {c.slot_id for c in original}.intersection(
        c.slot_id for c in reply.cards
    )
    first.state = replace(
        first.state,
        context=Context.model_validate_json(first.state.context.model_dump_json()),
    )
    reply = await second.send("xem lại")
    assert not reply.cards and not second.state.context.browse_pages
    reply = await first.send("Quầy thu ngân nằm ở đâu?")
    assert reply.action == Action.RETRIEVE_FAQ
    reply = await first.send("xem lại")
    assert tuple(reply.cards) == original
    reply = await first.send("giờ cuối cùng nhé")
    assert reply.action == Action.HANDOFF
    assert not first.state.context.browse_pages


@pytest.mark.anyio
async def test_booking_declaration_combined_priority_and_listing(browser):
    first = await browser.send("tôi muốn khám mắt")
    assert first.cards and first.slots.specialty == "Mắt"
    reply = await browser.send("chọn lịch có giá rẻ nhất và gần nhất")
    assert reply.cards and reply.slots.priority == "cheapest"
    assert "phí thấp nhất, rồi giờ sớm nhất" in reply.message
    assert (await browser.send("chọn lịch gần nhất")).cards
    assert (await browser.send("khám mắt đi")).cards
    previous = {c.slot_id for c in browser.state.cards}
    more = await browser.send("còn lịch nữa không?")
    assert more.cards and previous.isdisjoint(c.slot_id for c in more.cards)
    before = browser.state
    reply = await browser.send("còn khoa khác rẻ hơn nữa không?")
    assert "chưa có dịch vụ nào rẻ hơn Khám mắt" in reply.message
    assert browser.state == before
    assert "9 dịch vụ" in (await browser.send("tìm khoa rẻ nhất")).message
    reply = await browser.send("liệt kê ra đi")
    assert "Khám mắt (280.000 đồng)" in reply.message
    assert "Khám hô hấp (280.000 đồng)" in reply.message
    assert browser.state == before
    reply = await browser.send("có những khoa nào?")
    assert "Hô hấp" in reply.message and "Cơ xương khớp" in reply.message
    assert browser.state == before
    reply = await browser.send("liệt kê ra đi")
    assert "Các khoa" in reply.message
    browser.reset()
    assert not browser.schedule.catalog_query


@pytest.mark.anyio
async def test_user_transcript_price_questions_after_handoff(browser):
    await browser.send("hôm nay có những lịch nào?")
    reply = await browser.send("hô hấp thôi")
    assert reply.action == Action.NO_MATCH and reply.slots.specialty == "Hô hấp"
    await browser.send("ngày khác")
    assert (await browser.send("chọn cái số 1 đi")).action == Action.HANDOFF
    before = browser.state
    for question in (
        "ngoài hô hấp ra còn khoa nào rẻ hơn ko?",
        "dịch vụ nào rẻ hơn hô hấp không?",
        "có dịch vụ nào rẻ hơn hô hấp không?",
        "ngoài khoa hô hấp ra còn khoa nào rẻ hơn không?",
    ):
        reply = await browser.send(question)
        assert reply.action == Action.RETRIEVE_FAQ, reply.message
        assert "chưa có dịch vụ nào rẻ hơn" in reply.message
        assert "9 dịch vụ" in reply.message and "280.000" in reply.message
        assert reply.slots == before.slots and not reply.cards
    for question in ("dịch vụ nào rẻ nhất?", "rẻ nhất?", "à cái nào rẻ nhất?"):
        reply = await browser.send(question)
        assert reply.action == Action.RETRIEVE_FAQ and "9 dịch vụ" in reply.message
        assert reply.slots == before.slots


@pytest.mark.anyio
async def test_service_and_period_together_then_nearby_clock(browser):
    first = await browser.send("Tìm lịch khám mắt chiều mai")
    assert [c.start_at.hour for c in first.cards] == [17, 17, 17]
    reply = await browser.send("17:20")
    assert reply.action == Action.PRESENT_OPTIONS and len(reply.cards) == 1
    assert reply.cards[0].start_at.strftime("%H:%M") == "17:15"
    assert (await browser.send("xem lại")).cards == first.cards
    reply = await browser.send("sáng mai")
    assert len(reply.cards) == 2 and all(c.start_at.hour == 9 for c in reply.cards)
    assert (await browser.send("09:30")).action == Action.HANDOFF


@pytest.mark.anyio
async def test_browse_more_back_faq_and_select(browser):
    await browser.send("Có lịch nào gần nhất không?")
    first = await browser.send("mắt")
    assert first.slots.date == browser.source.days[0]
    assert first.cards and "gần nhất" in first.message
    second = await browser.send("Còn giờ nào khác không?")
    assert len(second.cards) == 3
    assert {c.slot_id for c in first.cards}.isdisjoint(c.slot_id for c in second.cards)
    assert (await browser.send("xem thêm")).action == Action.RESPOND
    assert (await browser.send("Quầy thu ngân ở đâu?")).action == Action.RETRIEVE_FAQ
    assert (
        await browser.send("Cho mình xem lại mấy lịch lúc nãy")
    ).cards == first.cards
    assert "280.000" in (await browser.send("Cái nào rẻ nhất?")).message
    assert "một bác sĩ" in (await browser.send("Có bác sĩ khác không?")).message
    chosen = await browser.send("giờ cuối cùng nhé")
    assert chosen.action == Action.HANDOFF
    assert chosen.cards[0].slot_id == first.cards[-1].slot_id
    assert not (await browser.send("xem lại")).cards


@pytest.mark.anyio
async def test_shift_switch_and_reset(browser):
    await browser.send("Tìm lịch khám hô hấp dưới 300k")
    await browser.send("xem thêm")
    reply = await browser.send("Thôi đổi sang chiều thứ sáu đi")
    assert reply.slots.date.weekday() == 4
    assert [c.start_at.hour for c in reply.cards] == [17, 17, 17]
    reply = await browser.send("Thôi, mình muốn khám mắt thay vì khám hô hấp")
    assert reply.slots.specialty == "Mắt" and reply.slots.max_price.value == 300000
    assert reply.cards and all(c.start_at.hour == 17 for c in reply.cards)
    assert (await browser.send("xem lại")).cards == reply.cards
    assert (await browser.send("ngày khác")).slots.date == browser.source.days[1]
    assert (await browser.send("ngày nào cũng được")).slots.date == browser.source.days[
        0
    ]
    assert (await browser.send("ngày 23/05 nhé")).slots.date == browser.source.days[2]
    browser.reset()
    reply = await browser.send("Tìm lịch khám mắt")
    assert reply.cards[0].start_at.hour == 9 and not reply.slots.max_price


@pytest.mark.anyio
async def test_explicit_date_and_constraints_need_consent(browser):
    browser.source.days.pop(0)
    reply = await browser.send("Tìm lịch khám mắt ngày mai")
    assert reply.action == Action.NO_MATCH and not reply.cards
    assert "22/05" in reply.message and reply.slots.date.day == 21
    reply = await browser.send("ngày khác")
    assert reply.cards and reply.slots.date.day == 22
    reply = await browser.send("sau 19h")
    assert not reply.cards and "18:00" in reply.message
    assert reply.slots.time_after.value == "19:00"
    assert not (await browser.send("xem lại")).cards
    assert (await browser.send("bỏ giới hạn giờ")).cards
    browser.reset()
    reply = await browser.send("Tìm lịch khám mắt dưới 250k")
    assert reply.action == Action.NO_MATCH and not reply.cards
    assert not (await browser.send("ngày nào cũng được")).cards


@pytest.mark.anyio
async def test_browsing_respects_safety_and_time(browser):
    browser.source.days.pop(0)
    reply = await browser.send("Tìm lịch khám mắt sau 17h")
    assert reply.slots.date.day == 22 and reply.cards[0].start_at.minute == 15
    assert (
        await browser.send("Tôi khó thở, còn giờ nào khác không?")
    ).action == Action.SAFETY_REDIRECT
    assert (await browser.send("Dừng tìm lịch")).action == Action.CANCEL
    assert not browser.state.cards


@pytest.mark.anyio
async def test_custom_specialty_does_not_fall_back_to_demo_aliases():
    seen = []

    def classify(phrase):
        seen.append(phrase)
        return "UNKNOWN"

    source = DemoSource(NOW, Specialty(frozenset({"khám phổi"}), classify))
    chat = PreviewChat(source, lambda _: "FAQ")
    reply = await chat.send("Tìm lịch khám phổi")
    assert seen == ["khám phổi"]
    assert not chat.state.pending_department and not reply.cards
    assert reply.action == Action.ASK_MISSING_SLOT


@pytest.mark.anyio
async def test_search_faq_interruption_and_selected_time():
    seen = []

    def faq(text):
        seen.append(text)
        return "FAQ nháp: Quầy thu ngân ở tầng trệt."

    chat = PreviewChat(DemoSource(NOW), faq)
    reply = await chat.send("mình muốn đặt lịch khám mắt, còn lịch nào ko?")
    assert reply.action == Action.ASK_MISSING_SLOT
    assert reply.slots.specialty == "Mắt" and not reply.slots.date
    reply = await chat.send("Ngày mai sau 17h dưới 300k")
    assert reply.action == Action.PRESENT_OPTIONS
    assert [c.start_at.strftime("%H:%M") for c in reply.cards] == [
        "17:15",
        "17:30",
        "18:00",
    ]
    assert all(c.price < 300000 for c in reply.cards)
    before = chat.state
    reply = await chat.send("Quầy thu ngân nằm ở đâu?")
    assert reply.action == Action.RETRIEVE_FAQ
    assert seen == ["Quầy thu ngân nằm ở đâu?"]
    assert "tầng trệt" in reply.message
    assert chat.state.slots == before.slots and chat.state.cards == before.cards
    reply = await chat.send("Chọn lịch thứ hai")
    assert reply.action == Action.HANDOFF
    assert reply.cards[0].slot_id == before.cards[1].slot_id
    assert not chat.state.cards
    chat.reset()
    assert not chat.state.slots.department_id and chat.version == 0


@pytest.mark.anyio
async def test_unavailable_price_and_day_do_not_offer_cards():
    chat = PreviewChat(DemoSource(NOW), lambda _: "FAQ")
    reply = await chat.send("Tìm lịch khám mắt ngày mai dưới 250k")
    assert reply.action == Action.NO_MATCH and not reply.cards
    chat.reset()
    reply = await chat.send("Tìm lịch khám mắt ngày 29/5/2027")
    assert reply.action == Action.NO_MATCH and not reply.cards


@pytest.mark.anyio
async def test_symptoms_keep_shared_safety_behavior():
    chat = PreviewChat(DemoSource(NOW), lambda _: "FAQ")
    reply = await chat.send("mình bị đau mắt thì đặt lịch như thế nào?")
    assert reply.action == Action.SAFETY_REDIRECT
    assert not reply.cards and not reply.slots.department_id


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text",
    [
        "mình bị đau mắt, bạn tìm giúp mình lịch khám mắt được ko?",
        "Tôi bị đau mắt, muốn đặt lịch khám mắt.",
    ],
)
async def test_explicit_booking_with_symptoms_and_short_date(text):
    chat = PreviewChat(DemoSource(NOW), lambda _: "FAQ")
    reply = await chat.send(text)
    assert reply.action == Action.ASK_MISSING_SLOT
    assert reply.slots.specialty == "Mắt"
    assert chat.state.context.resume == "date"
    reply = await chat.send("21/05")
    assert reply.action == Action.PRESENT_OPTIONS
    assert str(reply.slots.date) == "2027-05-21"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "text",
    [
        "Tôi bị đau mắt, đặt lịch khám mắt rồi kê đơn cho tôi.",
        "Tôi bị khó thở, tìm giúp lịch khám mắt.",
        "Tôi bị đau mắt, nên khám khoa nào? Đặt lịch giúp tôi.",
        "Tôi bị đau mắt, tìm lịch giúp tôi.",
    ],
)
async def test_no_inferred_department_or_medical_advice(text):
    chat = PreviewChat(DemoSource(NOW), lambda _: "FAQ")
    reply = await chat.send(text)
    assert reply.action == Action.SAFETY_REDIRECT
    assert not reply.slots.department_id and not reply.cards


@pytest.mark.anyio
@pytest.mark.parametrize("answer", ["02/01", "Ngày 02/01 nhé"])
async def test_short_new_year_date_asks_for_year_then_accepts_full_date(answer):
    chat = PreviewChat(
        DemoSource(datetime(2026, 12, 30, 12, tzinfo=VIETNAM)), lambda _: "FAQ"
    )
    await chat.send("Mình muốn đặt lịch khám mắt, còn lịch nào ko?")
    reply = await chat.send(answer)
    assert reply.action == Action.ASK_CLARIFICATION
    assert "02/01 năm nào" in reply.message
    assert not reply.slots.date
    reply = await chat.send("Ngày 02/01/2027 nhé")
    assert reply.action == Action.PRESENT_OPTIONS
    assert str(reply.slots.date) == "2027-01-02"


@pytest.mark.anyio
async def test_date_context_survives_faq_and_ignores_card_ordinal():
    chat = PreviewChat(DemoSource(NOW), lambda _: "Quầy thu ngân ở tầng trệt.")
    await chat.send("Tìm lịch khám mắt")
    reply = await chat.send("Quầy thu ngân ở đâu?")
    assert reply.action == Action.RETRIEVE_FAQ
    reply = await chat.send("Chọn lịch thứ hai")
    assert reply.action != Action.PRESENT_OPTIONS
    # Start again because an unsupported card selection is a separate turn.
    chat.reset()
    await chat.send("Tìm lịch khám mắt")
    await chat.send("Quầy thu ngân ở đâu?")
    reply = await chat.send("Ngày 21/05 nhé")
    assert reply.action == Action.PRESENT_OPTIONS


@pytest.mark.anyio
async def test_alias_confirmation_then_explicit_service_and_booking():
    chat = PreviewChat(DemoSource(NOW), lambda _: "FAQ", lambda _: Intent.ASK_SERVICE)
    for text in ("tôi cần tìm lịch khám xương khớp", "xương khớp"):
        reply = await chat.send(text)
        assert reply.action == Action.ASK_CLARIFICATION
        assert "Cơ xương khớp" in reply.message
        assert not reply.slots.department_id
    reply = await chat.send("đúng")
    assert reply.slots.specialty == "Cơ xương khớp"
    assert not reply.slots.service_id
    reply = await chat.send("dịch vụ khám cơ xương khớp")
    assert reply.slots.service_id and chat.state.context.resume == "date"
    reply = await chat.send("21/05")
    assert reply.action == Action.PRESENT_OPTIONS
    assert (await chat.send("17:00")).action == Action.HANDOFF


@pytest.mark.anyio
async def test_all_preview_services_and_separate_schedules():
    source = DemoSource(NOW)
    services = await source.services(None, NOW)
    assert len(services) == 9
    ids = set()
    for service in services:
        chat = PreviewChat(source, lambda _: "FAQ")
        reply = await chat.send(f"Tìm lịch {service.name} ngày mai")
        assert reply.action == Action.PRESENT_OPTIONS, service.name
        assert reply.slots.service_id == service.id
        ids.add(reply.cards[0].slot_id)
    assert len(ids) == 9
    chat = PreviewChat(source, lambda _: "FAQ", lambda _: Intent.ASK_SERVICE)
    reply = await chat.send("dịch vụ khám hô hấp")
    assert "Khám hô hấp" in reply.message
    assert not reply.slots.department_id
