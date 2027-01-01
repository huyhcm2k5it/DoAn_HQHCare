"""Only explicit Catalog choices can populate IDs without confirmation."""

import re
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from app.clients.catalog import Department, MedicalService
from app.nlu.departments import canonical, fold
from app.nlu.service_phrase import service_phrases


@dataclass(frozen=True)
class Resolution:
    department: Department | None = None
    service: MedicalService | None = None
    proposal: Department | None = None
    phrase: str | None = None
    question: str | None = None


def named(text, items, attribute="name"):
    names = service_phrases(
        text, [getattr(i, attribute) for i in items if i.status == "ACTIVE"]
    )
    return [i for i in items if i.status == "ACTIVE" and getattr(i, attribute) in names]


async def resolve(text, slots, catalog, departments, specialty, now):
    # "Khám nội tổng quát" names a department. Only a separate match
    # against Catalog services can identify the billable service.
    words = " " + fold(text) + " "
    if specialty.expanded and re.search(r"\b(?:hay|hoặc|hoac)\b", canonical(text)):
        return Resolution(question="Bạn muốn tìm một dịch vụ nào trước?")
    explicit = [
        d
        for d in named(text, departments)
        if canonical(text) == canonical(d.name)
        or " khoa " + fold(d.name) + " " in words
        or " kham " + fold(d.name) + " " in words
    ]
    if len(explicit) > 1:
        return Resolution(question="Bạn muốn khám khoa nào?")
    by_id = {d.id: d for d in departments}
    items = await catalog.services(None, at=now)
    services = [s for s in items if s.department_id in by_id and s.status == "ACTIVE"]
    chosen = named(text, services)
    phrases = service_phrases(text, specialty.phrases)
    # "Bố" (father) and "đúng" (correct) are not "bỏ" or "đừng".
    request = fold(re.sub(r"\b(?:bố|đúng|dùng)\b", " ", canonical(text)))
    if (phrases or chosen or explicit) and re.search(
        r"\b(?:khong|ko|k|dung|chua|bo)"
        r"(?: (?:phai|muon|can|di|chon|dat|lay|tim|lich|dich vu|co nhu cau))*"
        r" (?:kham|khoa)\b",
        request,
    ):
        return Resolution(question="Bạn muốn chọn khoa hoặc dịch vụ nào?")
    if phrases:
        # Prefer a longer Catalog name over a prefix like "khám tim", but
        # never choose between two independent mentions in one request.
        names = {canonical(item.name) for item in (*departments, *services)}
        names.update(map(canonical, phrases))
        # "Khám phổi và tim" elides the second "khám". Preserve the
        # distinction between "hay" (or) and "hãy" (please).
        alternatives = ["và " + p.removeprefix("khám ") for p in specialty.phrases]
        if (
            len(service_phrases(text, names)) > 1
            or service_phrases(text, alternatives)
            or re.search(r"\b(?:hay|hoặc|hoac)\b", canonical(text).removeprefix("hay "))
        ):
            return Resolution(question="Bạn muốn tìm một dịch vụ nào trước?")
    if len(chosen) > 1:
        return Resolution(
            question="Bạn muốn chọn dịch vụ nào? "
            + ", ".join(f"{s.name} ({by_id[s.department_id].name})" for s in chosen)
        )
    service = chosen[0] if chosen else None
    dept = explicit[0] if explicit else None
    if service and dept and service.department_id != dept.id:
        return Resolution(
            question="Dịch vụ và khoa chưa khớp. Bạn muốn giữ lựa chọn nào?"
        )
    if service:
        dept = by_id[service.department_id]
    if (
        dept
        and slots.department_id
        and dept.id != slots.department_id
        and not fold(text).startswith(("doi sang", "chuyen sang", "doi khoa"))
    ):
        return Resolution(
            question=f"Bạn muốn đổi sang khoa {dept.name}? Hãy nhập “Đổi sang khoa {dept.name}” để xác nhận."
        )
    if dept:
        return Resolution(dept, service)
    if phrases:
        phrase = phrases[0]
        proposed = await run_in_threadpool(
            specialty.suggest, phrase, slots, departments
        )
        return Resolution(proposal=proposed, phrase=phrase)
    if specialty.expanded:
        from app.dialogue.specialty_navigation import alias_request

        if alias_request(text):
            proposed = await run_in_threadpool(
                specialty.suggest, text, slots, departments
            )
            return Resolution(proposal=proposed, phrase=text)
    return Resolution()
