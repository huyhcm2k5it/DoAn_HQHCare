import re

from app.dialogue.resolution import named
from app.nlu.departments import fold


def priority_redirect(text: str) -> bool:
    return bool(
        re.search(
            r"\b(?:cap cuu|kho tho|khong tho|dau nguc|nguc dau|bat tinh|"
            r"tu tu|chay mau|chan doan|ke don|uong thuoc|lieu dung|"
            r"tu van thuoc|bi benh gi|co nguy hiem|chua benh|nen lam gi|thuoc gi)\b",
            fold(text),
        )
    )


def booking_only(text: str) -> bool:
    """Allow an explicit booking task, without making a clinical inference."""
    words = fold(text)
    if re.search(
        r"\b(?:cap cuu|kho tho|dau nguc|nguc dau|bat tinh|tu tu|chay mau|"
        r"chan doan|ke don|uong thuoc|lieu dung|tu van thuoc|bi benh gi|"
        r"nen kham khoa nao|co nguy hiem|chua benh|nen lam gi|thuoc gi)\b",
        words,
    ):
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
        re.search(
            r"\b(?:kho chiu|toi bi|em bi|bi dau|dau mat|nguc dau|ngua|nhuc|chong mat|sung mat|noi man|nen kham khoa nao|cap cuu|kho tho|dau nguc|bat tinh|tu tu|chay mau|chan doan|trieu chung|bi benh gi|ke don|uong thuoc|lieu dung|dau dau|sot cao|tu van thuoc)\b",
            fold(text),
        )
    )
