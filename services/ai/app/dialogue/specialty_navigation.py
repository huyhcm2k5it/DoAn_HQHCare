"""Navigation without clinical inference beyond a current reviewed route."""

import re
from uuid import uuid4

from app.db.sessions import Context, Decision, NavigationContext
from app.dialogue.requests import stop_request
from app.dialogue.safety import booking_only, explicit_service, priority_redirect
from app.nlu.departments import canonical, fold, verified_department
from app.nlu.specialty import affirmative
from app.schemas import Action, Reply, Slots


def symptom_request(text):
    return bool(
        re.search(
            r"\b(?:toi bi|minh bi|em bi|be bi|dau|nhuc|ngua|te tay|te chan|sung|"
            r"chong mat|kho chiu|ho nhieu|nen kham khoa nao|trieu chung)\b",
            fold(re.sub(r"\b(?:đầu|đâu)\b", "", canonical(text))),
        )
    )


def alias_request(text):
    words = fold(text)
    return bool(re.search(r"\b(?:kham|kiem tra|do|tu van dich vu)\b", words)) and not (
        symptom_request(text)
        or re.search(
            r"\b(?:khong|ko|dung|chua|gia|bao nhieu|giay to|thu tuc|o dau|hay|hoac)\b",
            words,
        )
    )


async def navigate(fsm, state, sid, turn, meta, now):
    specialty = fsm.specialty
    pending = state.context.navigation
    text = turn.text
    if (
        pending
        and pending.proposed_code
        and (affirmative(text) or fold(text).startswith("khong"))
    ):
        return None
    if not (symptom_request(text) or pending):
        return None
    if stop_request(fold(text)) or canonical(text) in {"dừng", "dừng rồi"}:
        return None
    # Let a separate explicit service/FAQ request leave or interrupt navigation.
    if (
        pending
        and not symptom_request(text)
        and re.search(
            r"\b(?:gia|bao nhieu|giay to|thu tuc|o dau|kham|doi sang|tim lich|dat lich|xin chao|cam on)\b",
            fold(text),
        )
    ):
        return None

    def reply(action, message, nav=None, dept=None):
        return Decision(
            Reply(
                session_id=sid,
                message_id=uuid4(),
                context_version=turn.context_version + 1,
                intent=None,
                action=action,
                message=message,
                slots=Slots(),
                cards=[],
                model_version=fsm.version,
                meta=meta,
            ),
            invalidate=True,
            pending_department=dept,
            context=Context(navigation=nav, resume="department" if dept else None),
        )

    if priority_redirect(text):
        return reply(
            Action.SAFETY_REDIRECT,
            "Hãy liên hệ nhân viên y tế hoặc dịch vụ cấp cứu khi khẩn cấp. Trợ lý không đánh giá mức độ bệnh.",
        )
    if (
        not pending
        and booking_only(text)
        and await explicit_service(text, fsm.catalog(meta.correlationId), now)
    ):
        return None
    policy = specialty.policy_loader(now) if specialty.policy_loader else None
    if not specialty.symptoms_enabled or not specialty.expanded or not policy:
        return reply(
            Action.SAFETY_REDIRECT,
            "Trợ lý chưa có hướng dẫn phù hợp để gợi ý nơi khám từ mô tả này. Bạn có thể liên hệ nhân viên y tế hoặc chọn dịch vụ trong danh mục.",
        )
    route = (
        next((r for r in policy.routes if r.id == pending.route_id), None)
        if pending
        else policy.route(text)
    )
    if pending and (
        pending.policy_version != policy.version
        or pending.model_version != specialty.release
    ):
        route = None
    if not route:
        return reply(
            Action.SAFETY_REDIRECT,
            "Chưa có hướng dẫn đã duyệt phù hợp với thông tin này. Bạn vui lòng liên hệ nhân viên y tế để được hỗ trợ chọn nơi khám.",
        )
    if pending and pending.proposed_code:
        valid_codes = {route.code} if route.code else set(route.choices.values())
        if pending.proposed_code not in valid_codes or pending.attempts >= 2:
            return reply(
                Action.SAFETY_REDIRECT,
                "Chưa xác nhận được lựa chọn. Bạn có thể chọn dịch vụ trong danh mục hoặc liên hệ nhân viên y tế.",
            )
        return reply(
            Action.ASK_CLARIFICATION,
            "Bạn có đồng ý với khoa vừa được gợi ý không? Hãy trả lời “đồng ý” hoặc “không”.",
            pending.model_copy(update={"attempts": pending.attempts + 1}),
            state.pending_department,
        )
    if pending:
        code = next(
            (c for t, c in route.choices.items() if canonical(t) == canonical(text)),
            None,
        )
        if not code:
            if pending.attempts >= 2:
                return reply(
                    Action.SAFETY_REDIRECT,
                    "Thông tin vẫn chưa đủ để chọn nơi khám. Bạn vui lòng liên hệ nhân viên y tế.",
                )
            return reply(
                Action.ASK_CLARIFICATION,
                route.question,
                pending.model_copy(update={"attempts": pending.attempts + 1}),
            )
    elif route.question:
        return reply(
            Action.ASK_CLARIFICATION,
            route.question,
            NavigationContext(
                route_id=route.id,
                policy_version=policy.version,
                model_version=specialty.release,
                attempts=1,
            ),
        )
    else:
        code = route.code
    # Reviewed content and model must agree. Never turn a high score into a clinical rule.
    from starlette.concurrency import run_in_threadpool

    prediction = await run_in_threadpool(specialty.classify, text)
    if prediction != code:
        return reply(
            Action.ASK_CLARIFICATION,
            "Chưa đủ căn cứ để gợi ý khoa. Bạn có thể chọn dịch vụ trong danh mục hoặc liên hệ nhân viên y tế.",
        )
    departments = await fsm.catalog(meta.correlationId).departments()
    dept = verified_department(code, departments)
    if not dept:
        return reply(
            Action.DATA_UNAVAILABLE,
            "Chưa xác minh được khoa đang hoạt động. Bạn vui lòng tra lại hoặc chọn dịch vụ thủ công.",
        )
    nav = NavigationContext(
        route_id=route.id,
        policy_version=policy.version,
        model_version=specialty.release,
        attempts=1,
        proposed_code=code,
    )
    return reply(
        Action.ASK_CLARIFICATION,
        f"Bạn muốn xem dịch vụ của khoa {dept.name} theo hướng dẫn đã duyệt phải không?",
        nav,
        dept.id,
    )
