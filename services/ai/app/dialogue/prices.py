"""Read-only price comparisons using active Catalog services and valid prices."""

import re

from app.dialogue.resolution import named
from app.nlu.departments import fold
from app.schemas import Action


def comparison(text):
    words = fold(text)
    if re.search(
        r"\b(?:khong|ko|dung) (?:can|muon|tim|chon|uu tien|re)\b|\b(?:bo|xoa) (?:uu tien|dieu kien)\b",
        words,
    ):
        return None
    if re.search(r"\b(?:tim|dat|chon|uu tien) (?:lich|gio|dich vu|re)\b", words):
        return None
    if re.search(r"\b(?:re nhat|(?:gia|chi phi) thap nhat)\b", words):
        return "cheapest"
    if "re hon" in words and re.search(r"\b(?:khoa|dich vu|ngoai)\b", words):
        return "cheaper"
    return None


def money(value):
    return f"{value:,}".replace(",", ".") + " đồng"


def compare_prices(services, departments, slots, text, now):
    kind = comparison(text)
    priced = [s for s in services if s.price and s.price.valid_at(now)]
    incomplete = len(priced) != len(services)
    if not priced:
        return "Chưa có giá còn hiệu lực để so sánh dịch vụ.", Action.DATA_UNAVAILABLE
    reference = None
    if kind == "cheaper":
        reference = named(text, services)
        depts = named(text, departments)
        if not reference and depts:
            reference = [
                s for s in services if any(s.department_id == d.id for d in depts)
            ]
        if not reference and not depts:
            # Use context only when the question omits the reference name.
            words = fold(text)
            if re.fullmatch(
                r"(?:co |con )?(?:khoa|dich vu) (?:nao|khac) re hon(?: nua)?(?: khong| ko)?",
                words,
            ):
                reference = [s for s in services if s.id == slots.service_id]
        if len(reference) != 1:
            return (
                "Bạn muốn so sánh với dịch vụ nào? Hãy nêu tên dịch vụ cụ thể.",
                Action.ASK_CLARIFICATION,
            )
        reference = reference[0]
        if reference not in priced:
            return (
                f"Chưa xác minh được giá hiện tại của {reference.name} để so sánh.",
                Action.DATA_UNAVAILABLE,
            )
        matches = [s for s in priced if s.price.amount_vnd < reference.price.amount_vnd]
    else:
        lowest = min(s.price.amount_vnd for s in priced)
        matches = [s for s in priced if s.price.amount_vnd == lowest]
    caveat = (
        " Một số dịch vụ chưa có giá còn hiệu lực nên chưa so sánh đầy đủ."
        if incomplete
        else ""
    )
    if not matches:
        message = f"Trong các dịch vụ có giá còn hiệu lực, chưa có dịch vụ nào rẻ hơn {reference.name} ({money(reference.price.amount_vnd)})."
        if len(priced) > 1 and len({s.price.amount_vnd for s in priced}) == 1:
            message += f" Cả {len(priced)} dịch vụ có giá đã tra đều bằng nhau."
    elif (
        len(priced) > 1
        and len({s.price.amount_vnd for s in priced}) == 1
        and not incomplete
        and not re.search(r"\b(?:liet ke|danh sach)\b", fold(text))
    ):
        message = f"Cả {len(priced)} dịch vụ trong danh mục hiện tại đều có giá {money(priced[0].price.amount_vnd)}, bằng nhau."
    else:
        label = (
            f"Rẻ hơn {reference.name}"
            if reference
            else "Các dịch vụ có giá thấp nhất trong danh mục đã tra"
        )
        message = (
            label
            + " gồm "
            + ", ".join(
                f"{s.name} ({money(s.price.amount_vnd)})"
                for s in sorted(matches, key=lambda s: (s.price.amount_vnd, s.name))
            )
            + "."
        )
    return message + caveat, Action.RETRIEVE_FAQ
