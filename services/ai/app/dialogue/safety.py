import re

from app.dialogue.resolution import named
from app.nlu.departments import canonical, fold

_PRIORITY_FOLD = re.compile(
    r"\b(?:cap cuu|kho tho|khong tho|tho gap|ngung tho|ngat xiu|bat tinh|hon me|"
    r"co giat|dau nguc|nguc dau|tuc nguc|dau that nguc|dot quy|yeu liet|meo mieng|"
    r"noi ngong|mat y thuc|sot cao|sot tren 39|sot 40|soc phan ve|sung moi|"
    r"tai nan|chan thuong nang|gay xuong|ngo doc|qua lieu|tu tu|tu hai|muon chet|"
    r"khong muon song|cat tay|chay mau|xuat huyet|non ra mau|ho ra mau|"
    r"di ngoai ra mau|tieu ra mau|dau bung du doi|dau dau du doi|"
    r"chan doan|ke don|ke toa|don thuoc|toa thuoc|uong thuoc|mua thuoc|dung thuoc|"
    r"doi thuoc|ngung thuoc|bo thuoc|tiem thuoc|lieu dung|lieu luong|khang sinh|"
    r"tu van thuoc|bi benh gi|mac benh gi|co phai benh|co bi benh|co nguy hiem|"
    r"nguy hiem khong|co sao khong|chua benh|cach chua|dieu tri|tri khoi|"
    r"nen lam gi|xu tri|thuoc gi)\b"
)
_PRIORITY_ACCENTED = re.compile(
    r"\b(?:bỏng nặng|bị bỏng|sưng mặt|phù mặt|phù nề mặt)\b"
)


def priority_redirect(text: str) -> bool:
    return bool(
        _PRIORITY_FOLD.search(fold(text)) or _PRIORITY_ACCENTED.search(canonical(text))
    )


def booking_only(text: str) -> bool:
    """Allow an explicit booking task, without making a clinical inference."""
    if priority_redirect(text):
        return False
    words = fold(text)
    if re.search(r"\b(?:nen kham khoa nao|kham khoa nao)\b", words):
        return False
    return bool(
        re.search(
            r"\b(?:dat|tim|tra)(?: (?:giup|ho|cho|minh|toi|em|ban))* (?:lich|gio|suat)\b",
            words,
        )
    )


async def explicit_service(text, catalog, now) -> bool:
    departments = {d.id for d in await catalog.departments() if d.status == "ACTIVE"}
    services = await catalog.services(None, at=now)
    return bool(named(text, [s for s in services if s.department_id in departments]))


def sensitive(text: str) -> bool:
    return bool(
        priority_redirect(text)
        or re.search(
            r"\b(?:kho chiu|toi bi|minh bi|em bi|be bi|con bi|bi dau|dau mat|"
            r"ngua|nhuc|chong mat|choang vang|sung mat|noi man|noi ban|noi khoi|"
            r"nen kham khoa nao|trieu chung|dau dau|ho keo dai|ho khan|ho co dom|"
            r"so mui|nghet mui|dau hong|rat hong|o chua|trao nguoc|day hoi|"
            r"buon non|tieu chay|hoi hop|met moi|cung khop|te tay|te chan)\b",
            fold(text),
        )
    )
