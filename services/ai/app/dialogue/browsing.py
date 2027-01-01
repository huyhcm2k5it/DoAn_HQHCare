"""Appointment browsing shared by terminal and persistent API sessions."""

import re
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.db.sessions import Context, Decision
from app.dialogue.fsm import Answer
from app.dialogue.interrupt import catalog_listing
from app.dialogue.prices import comparison
from app.dialogue.requests import date_reply
from app.nlu.departments import canonical, fold
from app.nlu.slots import WEEK, calendar_dates, local_time
from app.reco.rank import rank
from app.reco.search import search
from app.schemas import Action, Intent, Reply

NEAREST = re.compile(
    r"(?:(?:(?:co |con |tim |chon )?lich (?:nao )?(?:gan|som) nhat)(?: khong| ko)?"
    r"|ngay nao cung duoc|(?:ngay )?(?:gan|som) nhat)"
)
PERIOD = re.compile(
    r"(?:(?:thoi )?(?:doi|chuyen)(?: lich)? (?:sang |qua )?)?"
    r"(?:buoi )?(sang|chieu|toi)(?: (hom nay|mai|ngay mai|ngay mot|thu (?:hai|ba|tu|nam|sau|bay|[2-7])|chu nhat))?"
)
HOURS = {"sang": (0, 12), "chieu": (12, 18), "toi": (18, 24)}


async def booking_text(state, text, source, specialty):
    if state.context.resume in {"department", "service"} or canonical(text).startswith(
        "khám "
    ):
        name = re.sub(r" (?:thôi|nhé|nha|ạ|đi)$", "", canonical(text)).removeprefix(
            "dịch vụ "
        )
        phrase = "khám " + name
        if phrase in specialty.phrases:
            return phrase
        for service in await source.services(None, source.now):
            if canonical(service.name) in {name, phrase}:
                return "Tìm lịch " + service.name
    return text


class Schedule:
    def __init__(self, source, facility):
        self.source = source
        self.facility = facility
        self.reset()

    def reset(self):
        self.period = None
        self.previous = []
        self.catalog_query = None

    def explicit_day(self, words):
        if not WEEK.fullmatch(words):
            return words
        day = next(calendar_dates(words, self.source.now.date()))
        return day.strftime("%d/%m/%Y")

    async def service_period(self, text):
        # Only rewrite complete requests with an exact catalog service.
        request = re.sub(
            r"^(?:(?:mình|tôi) )?(?:muốn )?(?:(?:tìm|đặt) lịch )?", "", canonical(text)
        )
        if not request.startswith("khám "):
            return None
        for service in await self.source.services(None, self.source.now):
            prefix = canonical(service.name) + " "
            if request.startswith(prefix):
                tail = request.removeprefix(prefix)
                period = PERIOD.fullmatch(fold(tail))
                if period and not tail.startswith("tôi"):
                    day = self.explicit_day(period[2] or "")
                    return period[1], f"Tìm lịch {service.name} bỏ giới hạn giờ {day}"
        return None

    async def results(self, slots):
        result = await search(slots, self.source, self.source, self.source.now)
        if not self.period or not result.matches:
            return result
        start, end = HOURS[self.period]
        matches = tuple(
            c for c in result.matches if start <= local_time(c.start_at).hour < end
        )
        return replace(result, matches=matches)

    async def first(self, slots, days):
        best = None
        incomplete = False
        for day in days:
            query = slots.model_copy(update={"date": day, "selection_index": None})
            result = await self.results(query)
            if slots.priority == "cheapest":
                incomplete |= result.incomplete
                if result.matches:
                    key = min((c.price, c.start_at) for c in result.matches)
                    if best is None or key < best[0]:
                        best = key, query, result
            elif result.matches or result.incomplete:
                return query, rank(result, query, self.facility)
        if best:
            _, query, result = best
            if incomplete:
                result = replace(
                    result,
                    incomplete=True,
                    detail="Mới tra được một phần lịch trong khoảng ngày yêu cầu.",
                )
            return query, rank(result, query, self.facility)
        if incomplete:
            return slots, Answer(
                Action.DATA_UNAVAILABLE,
                "Chưa tra đủ lịch để so sánh phí. Bạn thử lại nhé.",
            )
        return slots, Answer(
            Action.NO_MATCH, "Không có lịch phù hợp trong các ngày đã tra."
        )

    async def options(self, slots, cid, now):
        result = await self.results(slots)
        answer = rank(result, slots, self.facility)
        if answer.action != Action.NO_MATCH:
            return answer
        # Never replace an explicit date or relax a filter without consent.
        later = [day for day in self.source.days if day > slots.date]
        query, other = await self.first(slots, later)
        if other.cards:
            return replace(
                answer,
                message=f"Không còn giờ phù hợp ngày {slots.date:%d/%m}. Ngày {query.date:%d/%m/%Y} còn lịch lúc {other.cards[0].start_at:%H:%M}. Nhập “ngày khác” để xem.",
            )
        if slots.time_after:
            relaxed = slots.model_copy(update={"time_after": None})
            available = await self.results(relaxed)
            if available.matches:
                last = max(c.start_at for c in available.matches)
                return replace(
                    answer,
                    message=f"Không có giờ phù hợp. Giờ muộn nhất còn trống là {last:%H:%M}. Nhập “bỏ giới hạn giờ” để xem lại.",
                )
        return answer

    async def handle(self, chat, turn, meta):
        state = chat.state
        slots, cards = state.slots, state.cards
        words = re.sub(r" (?:di|nhe|nha|a)$", "", fold(turn.text))
        active = slots.service_id and not (
            state.pending_department
            or state.context.paused
            or state.context.resume in {"department", "service"}
        )

        def respond(answer, query=slots, invalidate=False):
            return Decision(
                Reply(
                    session_id=chat.sid,
                    message_id=uuid4(),
                    context_version=turn.context_version + 1,
                    intent=Intent.UPDATE_REQUEST,
                    action=answer.action,
                    message=answer.message,
                    slots=query,
                    cards=list(answer.cards),
                    model_version=chat.process.version,
                    meta=meta,
                ),
                invalidate=invalidate,
                context=Context() if invalidate else state.context,
            )

        def info(message):
            return respond(Answer(Action.RESPOND, message))

        combined_priority = re.fullmatch(
            r"(?:tim|chon) lich (?:co gia )?re nhat va (?:gan|som) nhat", words
        )
        nearest = NEAREST.fullmatch(words) or combined_priority
        another = words in {
            "ngay khac",
            "doi ngay",
            "ngay tiep theo",
            "con ngay nao khac khong",
        }
        if nearest or another:
            if not active:
                return await chat.process(
                    state,
                    chat.sid,
                    turn.model_copy(update={"text": "Tìm lịch khám"}),
                    meta,
                )
            days = [
                d
                for d in self.source.days
                if not another or not slots.date or d > slots.date
            ]
            query_slots = (
                slots.model_copy(update={"priority": "cheapest"})
                if combined_priority
                else slots
            )
            query, answer = await self.first(query_slots, days)
            if not answer.cards:
                return info(answer.message) if cards else respond(answer)
            self.previous.clear()
            return respond(
                replace(
                    answer,
                    message=(
                        "Mình ưu tiên phí thấp nhất, rồi giờ sớm nhất. "
                        if combined_priority
                        else ""
                    )
                    + f"Ngày gần nhất phù hợp là {query.date:%d/%m/%Y}. "
                    + answer.message,
                ),
                query,
                True,
            )

        clock = re.fullmatch(
            r"(?:lúc |khoảng )?([01]?\d|2[0-3])(?::([0-5]\d)|h([0-5]\d)?)(?: đi| nhé| nha)?[.!?]*",
            turn.text.strip().lower(),
        )
        if cards and clock:
            target = cards[0].start_at.replace(
                hour=int(clock[1]), minute=int(clock[2] or clock[3] or 0)
            )
            if not any(c.start_at == target for c in cards):
                result = await self.results(slots)
                if result.matches:
                    closest = min(
                        result.matches,
                        key=lambda c: (abs(c.start_at - target), c.start_at),
                    )
                    single = rank(
                        replace(result, matches=(closest,)), slots, self.facility
                    )
                    self.previous.append(cards)
                    label = (
                        "Có giờ bạn hỏi."
                        if closest.start_at == target
                        else f"Không có giờ {target:%H:%M} phù hợp. Đây là giờ gần nhất."
                    )
                    return respond(
                        replace(
                            single,
                            message=label
                            + " Nhập giờ bên dưới để chọn hoặc “xem lại” để quay lại.",
                        )
                    )

        if cards and words in {
            "con gio nao khac khong",
            "con gio nao khac",
            "con gio nao khac ko",
            "gio khac",
            "xem them",
            "con lich nao khac khong",
            "con lich nua khong",
            "con lich nao nua khong",
        }:
            seen = {c.slot_id for page in [*self.previous, cards] for c in page}
            result = await self.results(slots)
            rest = tuple(c for c in result.matches if c.slot_id not in seen)
            if not rest:
                return info(
                    "Đã hết giờ khác phù hợp trong ngày. Nhập “ngày khác” hoặc “xem lại”."
                )
            self.previous.append(cards)
            return respond(rank(replace(result, matches=rest), slots, self.facility))
        if cards and re.fullmatch(
            r"(?:cho (?:minh|toi) )?xem lai(?: (?:may |cac )?(?:lich|gio)(?: luc nay| vua roi)?)?",
            words,
        ):
            page = self.previous.pop() if self.previous else cards
            return respond(
                Answer(
                    Action.PRESENT_OPTIONS,
                    "Đây là các giờ đã gợi ý. Bạn chọn giờ nào?",
                    page,
                )
            )
        if cards and words in {
            "co bac si khac khong",
            "con bac si nao khac khong",
            "doi bac si",
            "bac si khac",
        }:
            if not getattr(self.source, "simulated", True):
                doctors = await self.source.doctors(slots.department_id)
                others = [
                    d.display_name
                    for d in doctors
                    if d.status == "ACTIVE" and d.id not in {c.doctor_id for c in cards}
                ]
                return info(
                    "Các bác sĩ khác trong khoa gồm "
                    + ", ".join(others)
                    + ". Hãy nêu bác sĩ bạn muốn tra lịch."
                    if others
                    else "Danh mục hiện chưa có bác sĩ khác trong khoa này."
                )
            return info(
                "Mỗi khoa mô phỏng chỉ có một bác sĩ. Bạn có thể đổi giờ hoặc ngày khám."
            )
        if cards and words in {
            "cai nao re nhat",
            "gio nao re nhat",
            "lich nao re nhat",
        }:
            price = min(c.price for c in cards)
            times = ", ".join(f"{c.start_at:%H:%M}" for c in cards if c.price == price)
            cost = f"{price:,}".replace(",", ".")
            return info(
                f"Trong các giờ đang hiện, mức thấp nhất là {cost} đồng lúc {times}."
            )

        text = turn.text
        if (
            re.fullmatch(r"(?:liet ke(?: ra)?|danh sach)(?: di| nhe)?", fold(text))
            and self.catalog_query
        ):
            listing = catalog_listing(self.catalog_query)
            text = (
                (
                    "Liệt kê các khoa"
                    if listing == "department"
                    else "Liệt kê các dịch vụ"
                )
                if listing
                else "Liệt kê " + self.catalog_query
            )
        old_period = self.period
        combined = await self.service_period(text)
        if combined:
            self.period, text = combined
        elif active:
            period = PERIOD.fullmatch(words)
            if period and not canonical(text).startswith("tôi"):
                self.period = period[1]
                # The shared slot schema has a lower bound only. Keep the
                # upper bound in this terminal session, outside the API.
                text = "Tìm lịch bỏ giới hạn giờ " + self.explicit_day(period[2] or "")
            elif words in {"bo gioi han gio", "gio nao cung duoc", "bo dieu kien gio"}:
                self.period = None
                text = "Tìm lịch bỏ giới hạn giờ"
            elif (
                date_reply(text)
                or re.fullmatch(
                    r"(?:ngay mai|mai|ngay mot|hom nay|thu (?:hai|ba|tu|nam|sau|bay)|chu nhat)",
                    words,
                )
                and words != "thu hai"
            ):
                text = "Tìm lịch " + (
                    self.explicit_day(words) if WEEK.fullmatch(words) else text
                )
            elif re.fullmatch(
                r"(?:sau|từ|tu) \d{1,2}(?:h\d{0,2}|:\d{2})(?: đi| nhé)?[.!?]*",
                text.strip().lower(),
            ):
                self.period = None
            elif " thay vì " in canonical(text):
                target, old = canonical(text).split(" thay vì ", 1)
                services = await self.source.services(None, self.source.now)
                names = {canonical(s.name): s.id for s in services}
                target = re.sub(
                    r"^(?:thôi )?(?:mình |tôi )?(?:muốn |đổi sang )?", "", target
                )
                if target in names and names.get(old) == slots.service_id:
                    text = "Đổi sang " + target

        decision = await chat.process(
            state, chat.sid, turn.model_copy(update={"text": text}), meta
        )
        reply = decision.reply
        if reply.action == Action.RETRIEVE_FAQ and (
            comparison(text) or catalog_listing(text)
        ):
            self.catalog_query = text
        elif reply.intent not in {Intent.ASK_PRICE, Intent.ASK_SERVICE}:
            self.catalog_query = None
        if reply.action == Action.CANCEL:
            self.reset()
        elif (
            reply.action not in {Action.PRESENT_OPTIONS, Action.NO_MATCH}
            and decision.context.resume != "date"
        ):
            self.period = old_period
        if decision.invalidate or reply.action in {
            Action.HANDOFF,
            Action.PRESENT_OPTIONS,
        }:
            self.previous.clear()
        if (
            reply.action == Action.ASK_MISSING_SLOT
            and decision.context.resume == "date"
            and reply.slots.service_id
        ):
            query, answer = await self.first(reply.slots, self.source.days)
            if answer.cards:
                answer = replace(
                    answer,
                    message=f"Ngày gần nhất phù hợp là {query.date:%d/%m/%Y}. "
                    + answer.message,
                )
            elif answer.action == Action.NO_MATCH:
                answer = replace(
                    answer,
                    message=answer.message + " Bạn có thể đổi giờ hoặc ngân sách.",
                )
            return replace(
                decision,
                invalidate=True,
                context=Context(),
                reply=reply.model_copy(
                    update={
                        "slots": query,
                        "action": answer.action,
                        "message": answer.message,
                        "cards": list(answer.cards),
                    }
                ),
            )
        return decision


class LiveSource:
    simulated = False

    def __init__(self, catalog, appointments, now):
        self.catalog, self.appointments, self.now = (
            catalog,
            appointments,
            local_time(now),
        )
        self.days = [self.now.date() + timedelta(days=i) for i in range(7)]

    async def departments(self):
        return await self.catalog.departments()

    async def doctors(self, dept):
        return await self.catalog.doctors(dept)

    async def services(self, dept, at):
        return await self.catalog.services(dept, at=at)

    async def available(self, doctor, service, day):
        return await self.appointments.available(doctor, service, day)


class BrowsingDialogue:
    """Use a browser per turn, persisted only through the owner's snapshot."""

    def __init__(self, base, appointments, facility):
        self.base, self.appointments, self.facility = base, appointments, facility

    @property
    def now(self):
        return self.base.now

    @now.setter
    def now(self, value):
        self.base.now = value

    async def __call__(self, state, sid, turn, meta):
        from app.clients.catalog import CatalogUnavailable

        source = LiveSource(
            self.base.catalog(meta.correlationId),
            self.appointments(meta.correlationId),
            self.base.now(),
        )
        browser = Schedule(source, self.facility)
        browser.period = state.context.browse_period
        browser.previous = [tuple(page) for page in state.context.browse_pages]
        browser.catalog_query = state.context.browse_query
        base = replace(self.base, options=browser.options)
        chat = SimpleNamespace(state=state, sid=sid, process=base)
        try:
            text = await booking_text(state, turn.text, source, base.specialty)
            turn = turn.model_copy(update={"text": text})
            decision = await browser.handle(chat, turn, meta)
        except CatalogUnavailable:
            decision = await base(state, sid, turn, meta)
        context = decision.context.model_copy(
            update={
                "browse_period": browser.period,
                "browse_pages": [list(p) for p in browser.previous[-20:]],
                "browse_query": browser.catalog_query,
            }
        )
        return replace(decision, context=context)
