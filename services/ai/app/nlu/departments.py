import re
import unicodedata

NAMES = {
    "CXK": "Cơ xương khớp",
    "HOHAP": "Hô hấp",
    "MAT": "Mắt",
    "NGOAI": "Ngoại tổng quát",
    "NHI": "Nhi",
    "NOI": "Nội tổng quát",
    "TIEUHOA": "Tiêu hóa",
    "TIM": "Tim mạch",
    "TMH": "Tai Mũi Họng",
}


def fold(text: str) -> str:
    value = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join(
        re.findall(
            "[a-z0-9]+", "".join(c for c in value if not unicodedata.combining(c))
        )
    )


def canonical(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text.casefold())))


def eye_ambiguity(text: str) -> bool:
    raw = canonical(text)
    return bool(
        re.search(r"\b(?:mặt|mật|mất|mát|mạt)\b", raw)
        or re.search(
            r"\b(?:(?:da|khuon|rang ham|rua|be|gan|tui|ong|duong|dan) mat"
            r"|mat (?:ca|do (?:xuong|khoang)|khau))\b",
            fold(raw),
        )
    )


def nhi_ambiguity(text: str) -> bool:
    # "Nhĩ" can name part of the ear or heart. Do not turn it into "Nhi".
    return "nhi" not in canonical(text).split() or bool(
        re.search(
            r"\b(?:(?:mang|hom|voi|tam|rung) nhi|nhi (?:luong|do|that))\b",
            fold(text),
        )
    )


def dictionary(text: str) -> str | None:
    words = " " + canonical(text) + " "
    folded = " " + fold(text) + " "
    # An unsupported specialty plus a known one is not a unique match.
    if " da lieu " in folded or " rang ham mat " in folded:
        return None
    matches = []
    for code, name in NAMES.items():
        if (name == "Mắt" and eye_ambiguity(text)) or (
            name == "Nhi" and nhi_ambiguity(text)
        ):
            continue
        if " " + canonical(name) + " " in words or " " + fold(name) + " " in folded:
            matches.append(code)
    return matches[0] if len(matches) == 1 else None


def verified_department(code, departments):
    if code not in NAMES:
        return None
    found = [d for d in departments if d.status == "ACTIVE" and d.code == code]
    if len(found) != 1 or canonical(found[0].name) != canonical(NAMES[code]):
        return None
    return found[0]
