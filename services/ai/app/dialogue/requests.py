"""Context-sensitive interpretations layered over the shared extractor."""

import re

from app.nlu.departments import fold
from app.nlu.slots import CARD, PICK, WEEK, SlotPatch, extract_slots
from app.schemas import Intent, SlotCard, Slots


def pair_choice(words: str, cards: tuple[SlotCard, ...]) -> SlotPatch | None:
    """Resolve a comparison only for exactly two current cards with a unique winner."""
    match = re.fullmatch(
        rf"{PICK} (?:{CARD} )?(re|som|muon) hon trong (?:hai|2) {CARD}(?: nay| do)?",
        words,
    )
    if not match:
        return None
    if len(cards) != 2:
        return SlotPatch(Slots(), clarify=frozenset({"selection_index"}))
    values = [c.price if match[1] == "re" else c.start_at for c in cards]
    if values[0] == values[1]:
        return SlotPatch(Slots(), clarify=frozenset({"selection_index"}))
    best = max(values) if match[1] == "muon" else min(values)
    return SlotPatch(Slots(selection_index=values.index(best) + 1))


def declined_choice(words: str) -> bool:
    return bool(
        re.search(r"\b(?:dung|khong|ko|k|chua) (?:muon )?(?:chon|lay|chot)\b", words)
    )


def stop_request(words: str) -> bool:
    if re.search(r"\b(?:khong|ko|k|dung) (?:dung|ngung|bo)\b", words):
        return False
    return bool(
        re.search(
            r"\b(?:(?:dung|ngung|thoi) (?:tim|tra)|khong (?:tim|tra) (?:lich|gio) nua|bo toan bo yeu cau)\b",
            words,
        )
    )


def search_prefix(words: str) -> bool:
    # 'Từ sảnh ...' and 'Sau khi ...' are not time constraints.
    return bool(re.match(r"(?:tu|sau) \d", words))


def should_reset(words: str) -> bool:
    if re.search(
        r"\b(?:(?:dung|khong|ko|k) (?:xoa|bo|reset|dat lai)|giu (?:lai|nguyen))\b",
        words,
    ):
        return False
    return bool(
        re.search(r"\b(?:tu dau|xoa|bo het|bo toan bo|reset|dat lai|lam moi)\b", words)
    )


def interpret(text, intent, now):
    words = fold(text)
    patch = extract_slots(text, now=now, intent=intent)
    if intent == Intent.SELECT_OPTION:
        return patch, None
    if "can bang" in words:
        return None, "Bạn ưu tiên giờ sớm nhất hay phí thấp nhất?"
    changes = patch.values.model_dump()
    clear = set(patch.clear)
    clarify = set(patch.clarify)
    question = None
    if re.search(r"\bkhong can duoi \d+.* nua\b", words):
        changes.pop("max_price", None)
        clear.add("max_price")
        clarify.discard("max_price")
    if "kinh phi sinh vien" in words:
        changes["priority"] = "cheapest"
        if "max_price" not in changes:
            question = "Bạn có mức phí tối đa không?"
    if any(not match[2] for match in WEEK.finditer(words)):
        changes.pop("date", None)
        question = "Bạn muốn khám vào ngày cụ thể nào?"
    if changes or clear:
        clarify.discard("request")
    return SlotPatch(
        type(patch.values)(**changes), frozenset(clear), frozenset(clarify)
    ), question


def requested_doctors(text, doctors, confirmed):
    if confirmed:
        return [d for d in doctors if d.id == confirmed]
    words = " " + fold(text) + " "

    def match(d):
        name = re.sub(r"^(bac si|bs) ", "", fold(d.display_name))
        return " bac si " + name + " " in words

    return [d for d in doctors if d.status == "ACTIVE" and match(d)]
