"""Context-sensitive interpretations layered over the shared extractor."""

import re
from datetime import date

from app.nlu.departments import fold
from app.nlu.features import fold_accents, normalize
from app.nlu.slots import CARD, DAY, PICK, WEEK, SlotPatch, extract_slots, local_time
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


def offered_choice(text: str, cards: tuple[SlotCard, ...]) -> SlotPatch | None:
    """Resolve a complete short answer against the displayed cards only."""
    if not cards:
        return None
    words = fold_accents(normalize(text))
    suffix = r"(?: (?:di|nhe|nha|a))?[.!?]*"
    prefix = rf"(?:{PICK} )?(?:{CARD} )?"
    ordinal = re.fullmatch(prefix + r"(cuoi(?: cung)?|dau(?: tien)?)" + suffix, words)
    if ordinal:
        index = len(cards) if ordinal[1].startswith("cuoi") else 1
        return SlotPatch(Slots(selection_index=index))
    clock = re.fullmatch(
        prefix + r"([01]?\d|2[0-3])(?::([0-5]\d)|h([0-5]\d)?)" + suffix,
        words,
    )
    if clock:
        hour, minute, extra = clock.groups()
        target = f"{int(hour):02}:{minute or extra or '00'}"
        positions = [
            i
            for i, card in enumerate(cards, 1)
            if local_time(card.start_at).strftime("%H:%M") == target
        ]
    else:
        # A pasted card must match all displayed fields. Extra clauses, changed
        # prices, negation and references to a different date cannot select it.
        positions = []
        for i, card in enumerate(cards, 1):
            label = (
                f"{local_time(card.start_at):%d/%m/%Y %H:%M} · "
                f"{card.doctor_name} · {card.price:,} đồng"
            ).replace(",", ".")
            if words in {
                fold_accents(normalize(label)),
                fold_accents(normalize(f"{i}. {label}")),
            }:
                positions.append(i)
        if not positions:
            return None
    if len(positions) != 1:
        return SlotPatch(Slots(), clarify=frozenset({"selection_index"}))
    return SlotPatch(Slots(selection_index=positions[0]))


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


def date_reply(text: str) -> bool:
    return bool(
        re.fullmatch(
            rf"(?:ngay )?{DAY.pattern}(?: (?:nhe|nha|a|duoc khong|nhe ban))?[.!?]*",
            fold_accents(normalize(text)),
        )
    )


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
    if "date" in clarify:
        matches = list(DAY.finditer(fold_accents(normalize(text))))
        changes.pop("date", None)
        clarify.discard("date")
        question = "Bạn nhập một ngày hợp lệ theo dạng ngày/tháng/năm nhé."
        if len(matches) == 1:
            day, month, year = matches[0].groups()
            try:
                date(int(year or 2000), int(month), int(day))
                valid = True
            except ValueError:
                valid = False
            if valid and year is None:
                question = (
                    f"Bạn muốn ngày {int(day):02}/{int(month):02} năm nào? "
                    "Vui lòng nhập đủ ngày/tháng/năm."
                )
            elif valid:
                question = (
                    f"Ngày {matches[0][0]} không hợp lệ hoặc đã qua. "
                    f"Bạn chọn ngày từ {local_time(now):%d/%m/%Y} trở đi nhé."
                )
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
