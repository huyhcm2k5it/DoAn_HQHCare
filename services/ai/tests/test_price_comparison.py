from datetime import datetime, timedelta

import pytest

from app.dialogue.interrupt import catalog_answer
from app.dialogue.prices import comparison
from app.nlu.slots import VIETNAM
from app.schemas import Action, Intent, Slots
from training.preview_chat import DemoSource, PreviewChat

NOW = datetime(2027, 5, 20, 12, tzinfo=VIETNAM)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Prices(DemoSource):
    async def services(self, dept, at):
        services = await super().services(dept, at)
        return [
            s.model_copy(
                update={
                    "price": s.price.model_copy(
                        update={
                            "amount_vnd": 200000 if s.code == "EXAM_MAT" else 280000
                        }
                    )
                }
            )
            for s in services
        ]


@pytest.mark.anyio
async def test_price_ranking_reads_catalog_and_preserves_live_cards():
    chat = PreviewChat(Prices(NOW), lambda _: "FAQ", lambda _: None, proactive=True)
    await chat.send("Tìm lịch khám hô hấp ngày mai")
    before = chat.state
    reply = await chat.send("dịch vụ nào rẻ hơn hô hấp không?")
    assert "Khám mắt (200.000 đồng)" in reply.message
    assert reply.action == Action.RETRIEVE_FAQ
    assert chat.state == before and not reply.cards
    reply = await chat.send("dịch vụ nào rẻ nhất?")
    assert (
        "Khám mắt (200.000 đồng)" in reply.message
        and "Khám hô hấp (" not in reply.message
    )
    assert chat.state == before
    assert (await chat.send("09:30")).action == Action.HANDOFF


@pytest.mark.anyio
async def test_missing_expired_inactive_prices_and_unknown_reference():
    source = Prices(NOW)
    original = await source.services(None, NOW)
    items = [
        s.model_copy(update={"price": None if s.code == "EXAM_MAT" else s.price})
        for s in original
    ]

    async def services(dept, at):
        return items

    source.services = services
    message, action = await catalog_answer(
        source, Slots(), "dịch vụ nào rẻ nhất?", Intent.ASK_PRICE, NOW
    )
    assert "chưa so sánh đầy đủ" in message and "Khám mắt (" not in message
    assert action == Action.RETRIEVE_FAQ
    message, action = await catalog_answer(
        source, Slots(), "dịch vụ nào rẻ hơn khám mắt không?", Intent.ASK_PRICE, NOW
    )
    assert action == Action.DATA_UNAVAILABLE
    items[:] = [
        s.model_copy(
            update={
                "price": s.price.model_copy(
                    update={"effective_to": NOW - timedelta(seconds=1)}
                )
            }
        )
        for s in original
    ]
    assert (
        await catalog_answer(
            source, Slots(), "dịch vụ nào rẻ nhất?", Intent.ASK_PRICE, NOW
        )
    )[1] == Action.DATA_UNAVAILABLE
    items[:] = [
        s.model_copy(update={"status": "INACTIVE"}) if s.code == "EXAM_MAT" else s
        for s in original
    ]
    message, _ = await catalog_answer(
        source, Slots(), "dịch vụ nào rẻ nhất?", Intent.ASK_PRICE, NOW
    )
    assert "Khám mắt" not in message
    slots = Slots(service_id=original[0].id)
    message, action = await catalog_answer(
        source, slots, "dịch vụ nào rẻ hơn da liễu không?", Intent.ASK_PRICE, NOW
    )
    assert action == Action.ASK_CLARIFICATION


@pytest.mark.parametrize(
    "text",
    ["Bỏ ưu tiên rẻ nhất", "Không cần rẻ nhất", "Tìm lịch rẻ nhất", "Ưu tiên rẻ nhất"],
)
def test_comparison_does_not_intercept_search_or_removal(text):
    assert comparison(text) is None
