"""Navigation without clinical inference beyond a current reviewed route."""

import re
from uuid import uuid4

from app.db.sessions import Context, Decision, NavigationContext
from app.dialogue.requests import stop_request
from app.dialogue.safety import booking_only, explicit_service, priority_redirect
from app.nlu.departments import canonical, fold, verified_department
from app.nlu.specialty import affirmative
from app.schemas import Action, Reply, Slots

_SYMPTOM_ACCENTED = re.compile(
    r"\b(?:đỏ mắt|mờ mắt|cộm mắt|khô mắt|mắt khô|mỏi mắt|nhìn mờ|nổi khối|khối phồng|khối sưng|"
    r"sưng khớp|sưng đau|sưng nhẹ|đau|nhức|ngứa|mỏi|mệt mỏi|mệt người|mệt lả|"
    r"choáng nhẹ|chóng mặt|uể oải|tức bụng|tức vùng bụng|vướng cổ|rát họng|"
    r"nghẹt mũi|sổ mũi|ù tai|khàn tiếng|hắt hơi|ợ chua|đầy hơi|trào ngược|"
    r"buồn nôn|đi ngoài|biếng ăn|quấy khóc|sốt nhẹ|khó ngủ|mất ngủ|"
    r"không sâu giấc|hồi hộp|đánh trống ngực|tim đập nhanh|khò khè|đau bụng|"
    r"khô rát|huyết áp[^\n]{0,20}tăng cao)\b"
)
_SYMPTOM_FOLD = re.compile(
    r"\b(?:toi bi|minh bi|em bi|be bi|con bi|ba bi|ong bi|me bi|bo bi|"
    r"chong bi|vo bi|nguoi nha bi|bi sot|bi ho|bi dau|bi ngua|bi sung|"
    r"bi te|bi chong mat|bi met|dau|nhuc|ngua|te tay|te chan|te buot|"
    r"te nhuc|cung khop|sung khop|sung dau|sung nhe|sung am i|moi co|"
    r"moi khop|chong mat|choang vang|choang nhe|hoa mat|nhin mo|kho mat|"
    r"mat kho|moi mat|chay nuoc mat|kho chiu|kho ngu|mat ngu|khong sau giac|"
    r"ho nhieu|ho keo dai|ho khan|ho co dom|ho nhe|kho khe|so mui|nghet mui|"
    r"chay nuoc mui|hat hoi|u tai|nghe kem|khan tieng|rat hong|viem hong|"
    r"dau hong|vuong co|o chua|trao nguoc|day hoi|kho tieu|buon non|"
    r"tieu chay|tao bon|di ngoai|roi loan tieu hoa|hoi hop|danh trong nguc|"
    r"nhip tim nhanh|tim dap nhanh|huyet ap cao|met moi|met nguoi|met la|"
    r"ue oai|sut can|bieng an|cham tang can|quay khoc|noi ban|noi man|"
    r"noi khoi|khoi phong|nen kham khoa nao|kham khoa nao|trieu chung|"
    r"dau hieu|sot nhe|khong ngon giac|an khong ngon|tuc bung|tuc vung bung)\b"
)
_INTERRUPT_FAQ = re.compile(
    r"\b(?:gia|bao nhieu|giay to|thu tuc|o dau|dia chi|may gio|gio lam viec|"
    r"bao hiem|gui xe|bai do xe|kham|doi sang|tim lich|dat lich|xin chao|cam on)\b"
)


def format_question(route) -> str:
    if not route.choices:
        return route.question or ""
    options = "\n".join(
        f"{index}. {choice}" for index, choice in enumerate(route.choices, 1)
    )
    return (
        f"{route.question}\n{options}\n"
        "(Bạn có thể trả lời theo số thứ tự hoặc mô tả tương ứng.)"
    )


def symptom_request(text):
    raw = canonical(text)
    if _SYMPTOM_ACCENTED.search(raw):
        return True
    cleaned = re.sub(r"\b(?:đầu|đâu|dầu|dâu|dấu|đậu|đấu|đo|mổ)\b", "", raw)
    return bool(_SYMPTOM_FOLD.search(fold(cleaned)))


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
    if pending and not symptom_request(text) and _INTERRUPT_FAQ.search(fold(text)):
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
        resolved = route.resolve_choice(text)
        if not resolved:
            if pending.attempts >= 2:
                return reply(
                    Action.SAFETY_REDIRECT,
                    "Thông tin vẫn chưa đủ để chọn nơi khám. Bạn vui lòng liên hệ nhân viên y tế.",
                )
            return reply(
                Action.ASK_CLARIFICATION,
                format_question(route),
                pending.model_copy(update={"attempts": pending.attempts + 1}),
            )
        choice_text, code = resolved
        symptom_text = (pending.symptom_text or "")[:500] or None
        answers = [*pending.clarified_answers, text[:300]][-4:]
        # Use the resolved reviewed choice text so numeric replies like "số 2"
        # match the combined symptom + clarification format seen by SVM 2.
        classify_text = (
            f"{symptom_text}. {choice_text}" if symptom_text else choice_text
        )
        fallback_text = choice_text if symptom_text else None
    elif route.question:
        return reply(
            Action.ASK_CLARIFICATION,
            format_question(route),
            NavigationContext(
                route_id=route.id,
                policy_version=policy.version,
                model_version=specialty.release,
                attempts=1,
                symptom_text=text[:500],
            ),
        )
    else:
        code = route.code
        symptom_text = text[:500]
        answers = []
        classify_text = text
        fallback_text = None
    # Reviewed content and model must agree. Never turn a high score into a clinical rule.
    from starlette.concurrency import run_in_threadpool

    prediction = await run_in_threadpool(specialty.classify, classify_text)
    # On a 2-turn clarification, an ambiguous turn-1 phrase can pull the combined
    # vector below margin into ASK_MORE. Only when the combined check abstains
    # (never when it disagrees with another department), verify the reviewed choice.
    if prediction in ("ASK_MORE", "?") and fallback_text:
        prediction = await run_in_threadpool(specialty.classify, fallback_text)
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
        symptom_text=symptom_text,
        clarified_answers=answers,
    )
    return reply(
        Action.ASK_CLARIFICATION,
        f"Bạn muốn xem dịch vụ của khoa {dept.name} phải không?"
        + (
            " Đây là gợi ý nghiên cứu chưa được kiểm định lâm sàng."
            if policy.decision == "DRAFT"
            else ""
        ),
        nav,
        dept.id,
    )
