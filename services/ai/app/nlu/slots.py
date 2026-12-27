"""Deterministic extraction for the conditions representable in chat 1.2."""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from app.schemas import Intent, MaxPrice, Slots, TimeAfter

from .departments import eye_ambiguity, nhi_ambiguity
from .features import fold_accents, normalize

VIETNAM = timezone(timedelta(hours=7))
WEEKDAYS = ("hai", "ba", "tu", "nam", "sau", "bay")
# Literal department mentions only. Mapping a service to a suggested department
# is handled separately, after patient confirmation.
NAMES = {
    "Mắt": ("kham mat", "khoa mat", "lich mat", "nhan khoa"),
    "Tai Mũi Họng": ("tai mui hong", "tmh"),
    "Cơ xương khớp": ("co xuong khop",),
    "Hô hấp": ("ho hap",),
    "Tiêu hóa": ("tieu hoa",),
    "Da liễu": ("da lieu",),
    "Tim mạch": ("tim mach",),
    "Nhi": ("khoa nhi", "kham nhi", "nhi khoa"),
    "Nội": ("khoa noi", "kham noi", "noi khoa"),
    "Ngoại": ("khoa ngoai", "kham ngoai", "ngoai khoa"),
    "Răng Hàm Mặt": ("rang ham mat", "rhm"),
}
CLEAR = {
    "max_price": r"(?:phi|gia|tien|ngan sach|chi phi)",
    "time_after": r"(?:gio|thoi gian|khung gio)",
    "date": r"ngay",
    "priority": r"uu tien",
    "doctor_id": r"(?:bac si|bac)",
    "specialty": r"khoa",
    "service_id": r"dich vu",
}
REMOVE = r"\b(?:bo|go|xoa|khong can)(?: rieng)?(?: (?:gioi han|dieu kien|yeu cau|tran))?(?: ve| dung)? "
CLOCK = re.compile(
    r"(?<![\d/])(\d{1,2})\s*(?::\s*(\d{1,2})|(?:h|gio)(?:\s*(\d{1,2})(?: phut)?)?)"
    r"(?:\s*(sang|trua|chieu|toi(?! da)))?\b"
)
MONEY = re.compile(
    r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(nghin|ngan|k|trieu|vnd|dong|d)?\b"
)
DAY = re.compile(r"(?<![\d/-])\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}))?\b(?![/-])")
WEEK = re.compile(
    r"\b(?:thu (hai|ba|tu|nam|sau|bay|[2-7])|chu nhat)(?: tuan (nay|toi|sau))?\b"
)


@dataclass(frozen=True)
class SlotPatch:
    values: Slots
    clear: frozenset[str] = frozenset()
    clarify: frozenset[str] = frozenset()


def local_time(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("An offset-aware datetime is required")
    return value.astimezone(VIETNAM)


def needs_clarification(text: str) -> bool:
    """Reject unclear edits before a predicted stop or reset can discard state."""
    # 'đúng' and 'dùng' also fold to 'dung', but neither negates an edit.
    original = re.sub(r"\b(?:đúng|dùng)\b", "_", normalize(text))
    words = " ".join(re.findall(r"\w+", fold_accents(original)))
    if re.search(
        r"\b(?:bo|xoa|go)(?: (?:cai|muc|dieu kien|gioi han|bo loc|yeu cau))?"
        r" (?:do|day|nay|kia|ay|no|vua roi)\b",
        words,
    ):
        return True
    negation = r"\b(?:khong|ko|k|dung)(?: muon| duoc)? "
    if re.search(
        negation + r"(?:dung|ngung|huy|thoi|ket thuc|duoi|sau|tu|doi|chuyen)\b",
        words,
    ):
        return True
    # An explicit pause may include a request to retain the current filters.
    pause = re.search(r"\b(?:dung|ngung|thoi) (?:tim|tra)\b", words)
    return not pause and bool(
        re.search(negation + r"(?:bo|xoa|go|reset|dat lai)\b", words)
    )


def calendar_dates(text: str, today: date):
    for match in DAY.finditer(text):
        day, month, year = match.groups()
        yield date(int(year) if year else today.year, int(month), int(day))
    for match in re.finditer(r"\b(hom nay|(?:ngay )?mai|(?:ngay )?mot)\b", text):
        if match[0] == "mot":  # 'một' and 'mốt' fold to the same spelling.
            continue
        offset = {"hom nay": 0, "ngay mot": 2}.get(match[0], 1)
        yield today + timedelta(days=offset)
    for match in WEEK.finditer(text):
        word, week = match.groups()
        if word is None:
            index = 6
        elif word.isdigit():
            index = int(word) - 2
        else:
            index = WEEKDAYS.index(word)
        delta = index - today.weekday()
        if week in ("toi", "sau") or (week is None and delta < 0):
            delta += 7
        yield today + timedelta(days=delta)


def time_limit(match: re.Match) -> TimeAfter:
    hour, minutes, extra, period = match.groups()
    h, m = int(hour), int(minutes or extra or 0)
    before = match.string[: match.start()].rstrip()
    if re.search(r"(?:\btu|>=|≥)$", before):
        operator = ">="
    elif re.search(r"(?:\bsau|\bmuon hon|\btre hon|>)$", before):
        operator = ">"
    else:
        raise ValueError("Unknown time comparison")
    if period:
        if not 1 <= h <= 12:
            raise ValueError("Ambiguous clock")
        h = h % 12 + (0 if period == "sang" else 12)
    return TimeAfter(operator=operator, value=f"{h:02}:{m:02}")


def price_limit(match: re.Match) -> MaxPrice | None:
    digits, unit = match.groups()
    before = match.string[: match.start()].rstrip()
    if re.search(
        r"(?:\bkhong qua|\btoi da|\bkhong vuot qua|\blay ca dung|\btran(?: phi)?|\bngan sach(?: con)?|<=|≤)$",
        before,
    ):
        operator = "<="
    elif re.search(r"(?:\bduoi|\bit hon|\bre hon|<)$", before):
        operator = "<"
    elif not unit and "." not in digits and "," not in digits:
        return None
    elif re.search(r"\b(?:tran|ngan sach|tien kham) (?:xuong|len|con)$", before):
        operator = "<="
    else:
        raise ValueError("Unknown price comparison")
    value = int(digits.replace(".", "").replace(",", ""))
    if unit in ("k", "nghin", "ngan"):
        value *= 1000
    elif unit == "trieu":
        value *= 1_000_000
    elif not unit and value < 1000:
        raise ValueError("Missing price unit")
    return MaxPrice(operator=operator, value=value)


def removals(text: str) -> set[str]:
    fields = set()
    for key, phrase in CLEAR.items():
        if re.search(r"\b" + phrase + r" nao cung duoc\b", text):
            fields.add(key)
        for match in re.finditer(REMOVE + phrase + r"\b", text):
            fields.add(key)
            tail = text[match.end() :]
            for other, paired in CLEAR.items():
                if re.match(
                    r" (?:va|lan) (?:gioi han )?"
                    + paired
                    + r"(?=$|[,.!?]| di\b| nua\b)",
                    tail,
                ):
                    fields.add(other)
    return fields


# Match the whole request. A count, relative, price, time or negation must
# never become a card number just because the intent classifier says SELECT.
CARD = r"(?:lich|the|cai|suat|gio|khung(?: gio)?|ca|phuong an|goi y|dong)"
PICK = r"(?:(?:toi|minh|em|tui) )?(?:chon|lay|chot)(?: giup (?:toi|minh|em))?"
ORDINAL = re.compile(
    rf"(?:(?:{PICK}|cho (?:toi|minh|em)) )?(?:{CARD} )?"
    r"(?:(?:thu |so )?(?P<number>[123])|thu (?P<ordinal>nhat|hai|ba)"
    r"|so (?P<word>mot|hai|ba)|(?P<first>dau)(?: tien)?)"
    r"(?: vua goi y| trong danh sach| tren man hinh| o tren)?"
    r"(?: nhe| nha| a| di)?[.!]*"
)


def selection(text: str) -> SlotPatch:
    match = ORDINAL.fullmatch(text)
    # Bare 'thứ hai'/'thứ ba' may be a weekday.
    if not match or text.startswith("thu "):
        return SlotPatch(Slots(), clarify=frozenset({"selection_index"}))
    names = {"dau": 1, "nhat": 1, "mot": 1, "hai": 2, "ba": 3}
    word = match["ordinal"] or match["word"] or match["first"]
    index = int(match["number"]) if match["number"] else names[word]
    return SlotPatch(Slots(selection_index=index))


def extract_slots(
    text: str, *, now: datetime, intent: Intent = Intent.FIND_SLOT
) -> SlotPatch:
    today = local_time(now).date()
    original = normalize(text)
    text = fold_accents(original)
    if intent == Intent.SELECT_OPTION:
        return selection(text)

    values = {}
    unclear = set()
    clear = removals(text)

    def set_value(key, value):
        if key in clear or (key in values and values[key] != value):
            unclear.add(key)
        else:
            values[key] = value

    for specialty, aliases in NAMES.items():
        if any(re.search(rf"\b{alias}\b", text) for alias in aliases):
            if (specialty == "Mắt" and eye_ambiguity(original)) or (
                specialty == "Nhi" and nhi_ambiguity(original)
            ):
                continue
            set_value("specialty", specialty)

    if re.search(r"\b(?:som nhat|uu tien som|som (?:truoc|len dau))\b", text):
        set_value("priority", "earliest")
    if re.search(
        r"\b(?:re nhat|re truoc|uu tien re|(?:chi phi|gia) thap (?:nhat|truoc))\b", text
    ):
        set_value("priority", "cheapest")

    try:
        for value in calendar_dates(text, today):
            if value < today:
                unclear.add("date")
            set_value("date", value)
    except (ValueError, OverflowError):
        unclear.add("date")

    # Keep the pronoun "tôi" distinct from "tối" in time expressions.
    time_text = fold_accents(re.sub(r"\btôi\b", "_", original))
    rest = DAY.sub(" ", time_text)
    rest = WEEK.sub(" ", rest)
    # A period attached to a clock (e.g. "sau 5h sáng mai") is already
    # represented. A standalone morning/evening would require an upper bound.
    without_clocks = CLOCK.sub(" ", time_text)
    periods = re.sub(
        r"\b(?:(?:doi|chuyen|doi lich|chuyen lich) sang|(?:cho|giup) toi)\b",
        " ",
        without_clocks,
    )
    if re.search(
        r"\b(?:sang|toi) (?:nay|mai|thu|ngay)\b",
        periods,
    ):
        unclear.add("time_after")
    if re.search(r"\btuan (?:toi|nay|sau)\b|\d[/-]\d|\b(?:hom qua|ngay kia)\b", rest):
        unclear.add("date")
    for match in CLOCK.finditer(rest):
        try:
            set_value("time_after", time_limit(match))
        except ValueError:
            unclear.add("time_after")
    rest = CLOCK.sub(" ", rest)
    if re.search(
        r"\b(?:buoi (?:sang|chieu|toi)|truoc trua|(?:truoc|sau|luc) \d+|chieu|trua)\b",
        rest,
    ):
        unclear.add("time_after")

    for match in MONEY.finditer(rest):
        try:
            limit = price_limit(match)
            if limit is not None:
                set_value("max_price", limit)
        except ValueError:
            unclear.add("max_price")
    if needs_clarification(original) or re.search(r"\bkhong phai\b", text):
        unclear.add("request")
    if intent == Intent.UPDATE_REQUEST and not (clear or values or unclear):
        unclear.add("request")
    return SlotPatch(Slots(**values), frozenset(clear), frozenset(unclear))
