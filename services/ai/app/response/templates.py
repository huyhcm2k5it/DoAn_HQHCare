"""Vietnamese messages for verified FAQ answers and clarification prompts."""

from collections.abc import Sequence
from datetime import datetime

from app.nlu.slots import local_time
from app.reco.explanation import explain
from app.retrieval.faq import FAQTopic, FAQVersion
from app.schemas import SlotCard


def faq_answer(version: FAQVersion) -> str:
    return f"{version.answer.strip()}\nNguồn {version.source_ref.strip()} ({version.faq_code})."


def faq_clarification(topics: tuple[FAQTopic, ...]) -> str:
    # Avoid numbered options that could be mistaken for appointment cards.
    examples = "\n".join(f"• {t.question.strip()}" for t in topics[:3])
    if len(topics) > 3:
        return f"Bạn có thể nói rõ hơn về nội dung cần hỏi không? Ví dụ\n{examples}"
    return f"Bạn muốn hỏi về nội dung nào dưới đây?\n{examples}"


def _reason(card: SlotCard) -> str:
    amount = f"{card.price:,}".replace(",", ".")
    return (
        f"{card.reason.strip()} Cơ sở {card.facility}. "
        f"Phí tham khảo {amount} đồng. Nguồn {card.source}."
    )


def slot_explanations(cards: Sequence[SlotCard]) -> list[str]:
    """Preserve the ranker's order, including its actual tie-breaks and prices."""
    return [
        f"{local_time(card.start_at):%H:%M ngày %d/%m/%Y} · {card.doctor_name}. "
        f"{_reason(card)} Chưa giữ chỗ."
        for card in cards
    ]


def explain_slot(query: str, cards: Sequence[SlotCard], now: datetime) -> str:
    if not cards:
        return "Bạn muốn tìm lịch nào để mình kiểm tra lại?"
    # Let the shared resolver identify the requested time or ordinal.
    annotated = [card.model_copy(update={"reason": _reason(card)}) for card in cards]
    return (
        explain(query, annotated, now)
        or "Bạn muốn mình giải thích thẻ thứ mấy hoặc giờ nào?"
    )
