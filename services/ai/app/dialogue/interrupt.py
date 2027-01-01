from app.clients.catalog import CatalogUnavailable
from app.dialogue.prices import compare_prices, comparison
from app.dialogue.resolution import named
from app.nlu.departments import fold
from app.retrieval.adapter import FAQAdapter
from app.schemas import Action, Intent


def catalog_listing(text):
    words = fold(text)
    if words in {
        "co nhung khoa nao",
        "co khoa nao",
        "cac khoa",
        "danh sach khoa",
        "liet ke cac khoa",
        "co nhung dich vu nao",
        "co dich vu nao",
        "cac dich vu",
        "danh sach dich vu",
        "liet ke cac dich vu",
    }:
        return "department" if "khoa" in words else "service"
    return None


async def catalog_answer(catalog, slots, text, intent, now):
    departments = await catalog.departments()
    valid = {d.id for d in departments if d.status == "ACTIVE"}
    all_services = [
        s
        for s in await catalog.services(None, at=now)
        if s.department_id in valid and s.status == "ACTIVE"
    ]
    if intent == Intent.ASK_PRICE and comparison(text):
        return compare_prices(all_services, departments, slots, text, now)
    listing = catalog_listing(text)
    if intent == Intent.ASK_SERVICE and listing:
        if listing == "department":
            names = ", ".join(d.name for d in departments if d.status == "ACTIVE")
            return (
                f"Các khoa đang hoạt động gồm {names}."
                if names
                else "Chưa có khoa đang hoạt động trong danh mục."
            ), Action.RETRIEVE_FAQ
        names = ", ".join(s.name for s in all_services)
        return (
            f"Các dịch vụ đang hoạt động gồm {names}."
            if names
            else "Chưa có dịch vụ đang hoạt động trong danh mục."
        ), Action.RETRIEVE_FAQ
    services = named(text, all_services)
    depts = named(text, departments)
    if not services and depts:
        services = [
            s for s in all_services if any(s.department_id == d.id for d in depts)
        ]
    if not services and not depts and slots.service_id:
        services = [s for s in all_services if s.id == slots.service_id]
    if not services:
        return "Bạn muốn tra dịch vụ nào trong danh mục?", Action.ASK_MISSING_SLOT
    names = ", ".join(s.name for s in services)
    if intent == Intent.ASK_SERVICE:
        return f"Dịch vụ đang hoạt động gồm {names}.", Action.RETRIEVE_FAQ
    if len(services) > 1:
        return f"Bạn muốn xem giá dịch vụ nào? {names}", Action.ASK_CLARIFICATION
    item = services[0]
    if not item.price or not item.price.valid_at(now):
        raise CatalogUnavailable
    amount = f"{item.price.amount_vnd:,}".replace(",", ".")
    return (
        f"{item.name} có giá {amount} đồng theo danh mục hiện tại.",
        Action.RETRIEVE_FAQ,
    )


async def information(fsm, state, text, intent, cid, now):
    pending = None
    if intent in {Intent.ASK_PRICE, Intent.ASK_SERVICE}:
        message, action = await catalog_answer(
            fsm.catalog(cid), state.slots, text, intent, now
        )
    else:
        if isinstance(fsm.faq, FAQAdapter):
            result = await fsm.faq.lookup(text, cid, pending=state.context.faq)
            pending = result.pending
            answer = fsm.faq.render(result)
        else:
            answer = await fsm.faq(text, intent, state.slots, cid) if fsm.faq else None
        message = (
            answer or "Chưa có hướng dẫn đã duyệt. Bạn có thể liên hệ quầy tiếp nhận."
        )
        action = Action.RETRIEVE_FAQ if answer else Action.DATA_UNAVAILABLE
        if pending is not None:
            return message, Action.ASK_CLARIFICATION, pending
    if state.pending_department:
        dept = next(
            (
                d
                for d in await fsm.catalog(cid).departments()
                if d.id == state.pending_department
            ),
            None,
        )
        if dept:
            message += f" Bạn muốn xem dịch vụ của khoa {dept.name} phải không?"
    elif state.context.doctor:
        message += " Bạn có muốn giữ yêu cầu về bác sĩ vừa nêu không?"
    elif state.context.navigation and not state.context.navigation.proposed_code:
        message += " Bạn có thể trả lời tiếp câu hỏi chọn nơi khám ở trên nhé."
    elif state.cards:
        message += " Bạn có thể tiếp tục chọn trong các thẻ còn hiệu lực."
    elif state.context.resume == "date":
        message += " Bạn muốn khám ngày nào?"
    elif state.context.resume == "service":
        message += " Bạn chọn dịch vụ nào?"
    return message, action, pending
