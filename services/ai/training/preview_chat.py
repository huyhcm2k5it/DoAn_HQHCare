"""Interactive offline chat with the shared dialogue and simulated appointments."""

import argparse
import asyncio
import json
import re
from datetime import datetime, time, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import ValidationError

from app.clients.catalog import Department, Doctor, MedicalService
from app.db.sessions import ChatError, Snapshot
from app.dialogue.fsm import Dialogue
from app.ml.registry import Dependencies, check_bundle
from app.nlu.departments import NAMES, canonical
from app.nlu.intent import load_intent, predict_intent
from app.nlu.slots import VIETNAM
from app.nlu.specialty import Specialty
from app.reco.filters import AvailableSlot
from app.reco.handoff import recheck
from app.reco.rank import rank
from app.reco.search import search
from app.retrieval.minilm import EncoderSpec
from app.schemas import Action, Meta, Slots, Turn
from training.eval_faq import DEMO
from training.intent_v1 import OUTPUT as INTENT_V1
from training.preview_faq import DEFAULT_REPORT, preview
from training.preview_schedule import Schedule
from training.rules import predict_rule

FACILITY = "Cơ sở mô phỏng"
PHRASES = (
    Path(__file__).resolve().parents[1] / "data/specialties/v2/approved-phrases.json"
)
# Offline dictionary for approved aliases that do not contain a department name.
ALIASES = {
    "khám xương khớp": "CXK",
    "khám phổi": "HOHAP",
    "khám nhãn khoa": "MAT",
    "khám ngoại khoa tổng quát": "NGOAI",
    "khám trẻ em": "NHI",
    "khám tim": "TIM",
    "khám tmh": "TMH",
}


def team_models(
    specialty_version="v2", specialty_root=None, symptoms=False, facility=""
):
    """Load the locked team run and the specialty model locally, without Neon."""
    from app.ml.encoder import encode
    from training.prepare_specialty import MANIFEST, RELEASE
    from training.train_specialty import validate_model

    revision = EncoderSpec.local().revision
    model, _, _ = check_bundle(
        INTENT_V1.parent / "team", Dependencies("", "", revision)
    )
    if specialty_version != "v2" or specialty_root is not None:
        from types import SimpleNamespace

        from app.bootstrap import load_specialty
        from app.settings import Settings

        special = load_specialty(
            SimpleNamespace(root=specialty_root or RELEASE.parents[1]),
            Settings(
                specialty_version=specialty_version,
                encoder_version=revision,
                specialty_symptoms_enabled=symptoms,
                facility_code=facility,
            ),
        )
        if not special.classifier:
            raise ValueError("Requested specialty package is unavailable")
        return model, special
    weights = json.loads((RELEASE / "specialty-model.json").read_bytes())
    validate_model(weights, revision)
    phrases = json.loads(PHRASES.read_bytes())
    if (
        weights["dataset"] != json.loads(MANIFEST.read_bytes())["sha256"]
        or json.loads((RELEASE / "approved-phrases.json").read_bytes()) != phrases
    ):
        raise ValueError("Gói chuyên khoa khác dữ liệu v2. Hãy kiểm tra lại gói.")
    return model, Specialty.from_model(weights, encode, revision, phrases)


def preview_id(code, kind):
    return uuid5(NAMESPACE_URL, f"preview:{code}:{kind}")


class DemoSource:
    """Seven days of simulated read-only data, with no external connections."""

    def __init__(self, now, specialty=None):
        self.now = now
        self.days = [now.date() + timedelta(days=i) for i in range(1, 8)]
        self.specialty = specialty or Specialty(
            frozenset(json.loads(PHRASES.read_bytes())), ALIASES.__getitem__
        )
        self.depts = [
            Department(
                id=preview_id(code, "dept"), code=code, name=name, status="ACTIVE"
            )
            for code, name in NAMES.items()
        ]

    async def departments(self):
        return self.depts

    async def doctors(self, dept):
        return [
            Doctor(
                id=preview_id(d.code, "doctor"),
                departmentId=d.id,
                displayName="Bác sĩ An (mô phỏng)"
                if d.code == "MAT"
                else f"Bác sĩ khoa {d.name} (mô phỏng)",
                status="ACTIVE",
            )
            for d in self.depts
            if dept is None or dept == d.id
        ]

    async def services(self, dept, at):
        return [
            MedicalService(
                id=preview_id(d.code, "service"),
                departmentId=d.id,
                code=f"EXAM_{d.code}",
                name="Khám tổng quát mẫu"
                if d.code == "NOI"
                else f"Khám {d.name.lower()}",
                status="ACTIVE",
                price={
                    "priceVersionId": preview_id(d.code, "price"),
                    "revision": 1,
                    "itemId": preview_id(d.code, "service"),
                    "itemType": "EXAM",
                    "amountVnd": 280000,
                    "effectiveFrom": self.now - timedelta(days=1),
                },
            )
            for d in self.depts
            if dept is None or dept == d.id
        ]

    async def available(self, doctor, service, day):
        if day not in self.days or not any(
            doctor == preview_id(d.code, "doctor")
            and service == preview_id(d.code, "service")
            for d in self.depts
        ):
            return []
        result = []
        for hour, minute in ((9, 0), (9, 30), (17, 0), (17, 15), (17, 30), (18, 0)):
            start = datetime.combine(day, time(hour, minute), tzinfo=VIETNAM)
            result.append(
                AvailableSlot(
                    slotId=uuid5(NAMESPACE_URL, f"preview:{service}:{start}"),
                    doctorId=doctor,
                    serviceId=service,
                    startAt=start,
                    endAt=start + timedelta(minutes=15),
                    available=2,
                )
            )
        return result

    async def options(self, slots, cid, now):
        return rank(await search(slots, self, self, now), slots, FACILITY)

    async def handoff(self, slots, card, cid, now):
        return await recheck(slots, card, self, self, now, FACILITY)


class PreviewChat:
    def __init__(
        self, source, faq, predict=predict_rule, version="M0-demo", *, proactive=False
    ):
        self.source = source
        self.schedule = Schedule(source, FACILITY) if proactive else None

        async def lookup(text, intent, slots, cid):
            return await asyncio.to_thread(faq, text)

        self.process = Dialogue(
            predict,
            version,
            lambda _: source,
            self.schedule.options if self.schedule else source.options,
            source.handoff,
            faq=lookup,
            specialty=source.specialty,
            now=lambda: source.now,
        )
        self.reset()

    def reset(self):
        if self.schedule:
            self.schedule.reset()
        self.state = Snapshot(Slots())
        self.sid = uuid4()
        self.version = 0

    async def send(self, text):
        # Expand only a complete short reply to a pending service question.
        if self.state.context.resume in {"department", "service"} or canonical(
            text
        ).startswith("khám "):
            name = re.sub(r" (?:thôi|nhé|nha|ạ|đi)$", "", canonical(text)).removeprefix(
                "dịch vụ "
            )
            phrase = "khám " + name
            if phrase in self.source.specialty.phrases:
                text = phrase
            else:
                for service in await self.source.services(None, self.source.now):
                    if canonical(service.name) in {name, phrase}:
                        text = "Tìm lịch " + service.name
                        break
        turn = Turn(
            text=text, locale="vi-VN", request_id=uuid4(), context_version=self.version
        )
        meta = Meta(correlationId=f"preview-{uuid4()}")
        if self.schedule:
            decision = await self.schedule.handle(self, turn, meta)
        else:
            decision = await self.process(self.state, self.sid, turn, meta)
        reply = decision.reply
        cards = self.state.cards
        if decision.invalidate or reply.action in (Action.HANDOFF, Action.CANCEL):
            cards = ()
        if reply.action == Action.PRESENT_OPTIONS:
            cards = tuple(reply.cards)
        self.state = Snapshot(
            reply.slots,
            cards,
            decision.pending_department,
            decision.pending_suggestion,
            decision.context,
        )
        self.version = reply.context_version
        return reply


def display(reply):
    print(reply.message)
    if reply.action == Action.PRESENT_OPTIONS:
        for i, card in enumerate(reply.cards, 1):
            print(
                f"  {i}. {card.start_at.astimezone(VIETNAM):%d/%m/%Y %H:%M}"
                f" · {card.doctor_name} · {card.price:,} đồng".replace(",", ".")
            )
    elif reply.action == Action.HANDOFF:
        card = reply.cards[0]
        print(f"Đã chọn {card.start_at.astimezone(VIETNAM):%d/%m/%Y %H:%M}.")
        print("Đã kiểm tra lại lịch mô phỏng. Đến đây kết thúc bước thử chọn lịch.")


def help_text():
    print(
        'Thử "Còn giờ nào khác không?", "Xem lại", "Ngày khác" hoặc "Đổi sang chiều thứ sáu".'
    )
    print('Thử "Mình muốn đặt lịch khám mắt, còn lịch nào ko?"')
    print('Sau đó "Ngày mai sau 17h dưới 300k", rồi "Chọn lịch thứ hai".')
    print('Hỏi chen "Quầy thu ngân nằm ở đâu?" hoặc "Đi khám cần mang giấy tờ gì?".')
    print('Thử "Tìm lịch khám xương khớp", xác nhận khoa rồi chọn dịch vụ được gợi ý.')
    print(
        "/new bắt đầu lại · /help hướng dẫn · /exit thoát. Mỗi câu nhập trên một dòng."
    )


async def run(args):
    raw = (DEMO / "drafts.json").read_bytes()
    report = json.loads(args.report.read_bytes())
    ask = preview(report, raw)
    predict, version = predict_rule, "M0-demo"
    specialty = None
    model = None
    if args.team:
        model, specialty = team_models(
            args.specialty_version, args.specialty_root, args.symptoms, args.facility
        )
        classify = specialty.classifier

        def trace_specialty(phrase):
            nonlocal specialty_code
            specialty_code = classify(phrase)
            return specialty_code

        if args.trace:
            from dataclasses import replace

            specialty = replace(specialty, classifier=trace_specialty)
    elif args.model_dir or args.candidate:
        candidate = args.candidate or "M2"
        model = load_intent(
            args.model_dir or INTENT_V1,
            candidate=candidate,
            demo=True,
            encoder_version=EncoderSpec.local().revision if candidate == "M3" else None,
        )

    if model is not None:

        def predict(text):
            result = predict_intent(text, model)
            return None if result.ask_again else result.intent

        version = f"{model.name}-team" if args.team else f"{model.name}-demo"
    now = datetime.now(VIETNAM)
    source = DemoSource(now, specialty)

    def trace_prediction(text):
        nonlocal used_classifier
        used_classifier = True
        return predict(text)

    chat = PreviewChat(
        source,
        ask,
        trace_prediction if args.trace else predict,
        version,
        proactive=not args.ask_date,
    )
    print(f"CHAT MÔ PHỎNG · Ý định {version} · FAQ nháp {report['candidate']}.")
    print(
        f"Gợi ý khoa bằng gói {args.specialty_version}."
        if args.team
        else "Gợi ý khoa bằng từ điển demo."
    )
    print(
        f"Hôm nay {now:%d/%m/%Y}. Có {len(source.depts)} khoa, phí mô phỏng 280.000 đồng,"
        f" lịch từ {source.days[0]:%d/%m/%Y} đến {source.days[-1]:%d/%m/%Y}."
    )
    print(
        "Dữ liệu lịch và FAQ dùng để thử trên máy. Chọn lịch tại đây chưa tạo đặt hẹn."
    )
    print("Các khoa: " + ", ".join(NAMES.values()))
    help_text()
    questions = iter(args.questions) if args.questions else None
    while True:
        if questions is None:
            text = input("\nBạn > ").strip()
        else:
            text = next(questions, None)
            if text is None:
                break
            print(f"\nBạn > {text}")
        if text in {"/exit", "/quit"}:
            break
        if not text:
            continue
        selected = ask.select(text)
        if selected is not None:
            print(selected)
        elif text == "/new":
            chat.reset()
            print("Đã bắt đầu cuộc trò chuyện mới.")
        elif text == "/help":
            print("Các khoa: " + ", ".join(NAMES.values()))
            help_text()
        else:
            try:
                used_classifier = False
                specialty_code = None
                reply = await chat.send(text)
                if args.trace:
                    origin = version if used_classifier else "Luật hội thoại"
                    if specialty_code is not None:
                        origin += " · SVM 2 → " + NAMES.get(
                            specialty_code, "chưa đủ căn cứ"
                        )
                    print(
                        f"[{origin} · {reply.intent or 'chưa gán ý định'} · {reply.action}]"
                    )
                display(reply)
                if chat.state.pending_department:
                    print(
                        "Trả lời “đúng” để xem dịch vụ hoặc “không” để chọn khoa khác."
                    )
            except ChatError as error:
                print(f"Lượt chat lỗi {error.code}. Dùng /new để thử lại.")
            except ValidationError:
                print("Câu nhập chưa hợp lệ. Dùng tối đa 2.000 ký tự mỗi lượt.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ask-date",
        action="store_true",
        help="Ask for an explicit date instead of browsing the simulated week",
    )
    parser.add_argument(
        "--team",
        action="store_true",
        help="Use locked team intent and specialty v2 locally",
    )
    parser.add_argument("--specialty-version", default="v2")
    parser.add_argument("--specialty-root", type=Path)
    parser.add_argument(
        "--symptoms", action="store_true", help="Requires a current reviewed policy"
    )
    parser.add_argument("--facility", default="")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument(
        "--model-dir", type=Path, help="Trusted local demo intent bundle"
    )
    parser.add_argument(
        "--candidate",
        choices=("M1", "M2", "M3"),
        help="Use a trained demo classifier from artifacts/intent-v1 or --model-dir",
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Show which turns use the intent classifier or dialogue rules",
    )
    parser.add_argument("questions", nargs="*")
    args = parser.parse_args()
    if not args.team and (
        args.specialty_version != "v2"
        or args.specialty_root
        or args.symptoms
        or args.facility
    ):
        parser.error("Specialty package options require --team.")
    if args.team and (args.model_dir or args.candidate):
        parser.error("--team dùng gói đã khóa. Bỏ --candidate và --model-dir.")
    try:
        asyncio.run(run(args))
    except (KeyboardInterrupt, EOFError):
        return
    except (OSError, ValueError, RuntimeError, ImportError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
