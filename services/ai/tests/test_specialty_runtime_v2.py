"""SVM 2 opt-in with real dialogue, Catalog and Appointment adapters."""

import asyncio
import json
from contextlib import AsyncExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import httpx
import numpy as np
import pytest

from app import bootstrap
from app.clients.catalog import Department, MedicalService
from app.db.sessions import Snapshot
from app.dialogue.resolution import resolve
from app.ml import encoder
from app.nlu.departments import NAMES, dictionary, verified_department
from app.nlu.service_phrase import service_phrases
from app.nlu.slots import extract_slots
from app.nlu.specialty import Specialty, confirm
from app.schemas import Action, Meta, Slots, Turn
from app.settings import Settings
from training.eval_conversations import NOW


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    revision = bootstrap.EncoderSpec.local().revision
    labels = sorted(NAMES)
    # Synthetic vectors exercise the full model loader without downloading weights.
    weights = np.zeros((len(labels), 384))
    weights[labels.index("MAT"), 0] = 1
    model = {
        "encoder": revision,
        "labels": labels,
        "weights": weights.tolist(),
        "bias": [0] * len(labels),
        "minimum": 0.1,
        "margin": 0.2,
    }
    folder = tmp_path / "specialty/v2"
    folder.mkdir(parents=True)
    (folder / "specialty-model.json").write_text(json.dumps(model), encoding="utf8")
    (folder / "approved-phrases.json").write_text('["khám nhãn khoa"]', encoding="utf8")
    encode = Mock(return_value=np.eye(1, 384))
    monkeypatch.setattr(encoder, "encode", encode)
    return SimpleNamespace(
        root=tmp_path,
        engine=None,
        folder=folder,
        encode=encode,
        settings=Settings(
            specialty_version="v2",
            encoder_version=revision,
            identity_url="http://identity",
            catalog_url="http://catalog",
            appointment_url="http://appointment",
            facility_code="A",
            facility_name="Cơ sở A",
        ),
    )


def test_optional_bundle_failures_are_isolated(bundle):
    cfg = bundle.settings
    for version in ("", "../v2", "missing"):
        cfg.specialty_version = version
        assert bootstrap.load_specialty(bundle, cfg) == Specialty()
    cfg.specialty_version = "v2"
    stale = cfg.model_copy(update={"encoder_version": "other"})
    assert bootstrap.load_specialty(bundle, stale) == Specialty()
    bundle.encode.assert_not_called()
    bundle.encode.side_effect = OSError
    assert bootstrap.load_specialty(bundle, cfg) == Specialty()
    bundle.encode.assert_called_once()


@pytest.mark.parametrize(
    "file,data",
    [
        ("specialty-model.json", "{"),
        ("specialty-model.json", "{}"),
        ("approved-phrases.json", '["  "]'),
        ("approved-phrases.json", '{"invalid": []}'),
    ],
)
def test_invalid_files_never_enable_predictions(bundle, file, data):
    (bundle.folder / file).write_text(data, encoding="utf8")
    assert bootstrap.load_specialty(bundle, bundle.settings) == Specialty()
    bundle.encode.assert_not_called()


def test_catalog_code_name_and_identity_must_match():
    assert set(NAMES) == {
        "MAT",
        "NOI",
        "NGOAI",
        "NHI",
        "TMH",
        "CXK",
        "TIM",
        "TIEUHOA",
        "HOHAP",
    }
    for code, name in NAMES.items():
        d = Department(id=uuid4(), code=code, name=name, status="ACTIVE")
        assert dictionary(name) == code
        assert verified_department(code, [d]) == d
        assert not verified_department(code, [d.model_copy(update={"name": "Khác"})])
        inactive = d.model_copy(update={"status": "INACTIVE"})
        replacement = d.model_copy(update={"id": uuid4()})
        assert not confirm("đúng", d.id, [inactive, replacement])
        assert not confirm("đúng", d.id, [d, replacement])


@pytest.mark.parametrize(
    "text",
    [
        "Khám mật độ xương",
        "Khám mắt cá chân",
        "Khám màng nhĩ",
        "khám nhĩ lượng",
        "kham tui mat",
        "kham nhi luong",
    ],
)
def test_accent_folding_does_not_turn_homonyms_into_eye_or_pediatric_visits(text):
    assert dictionary(text) is None
    assert not service_phrases(text, ["Khám mắt", "Khám nhi"])
    assert extract_slots(text, now=NOW).values.specialty is None


@pytest.mark.parametrize(
    "text",
    [
        "Tôi không muốn khám phổi",
        "Tôi không có nhu cầu khám phổi",
        "Tìm lịch khám phổi hay khám tim",
        "Tìm lịch khám phổi và tim",
        "Tìm lịch khám phổi và khám mắt",
        "Đừng đặt lịch khám mắt",
    ],
)
def test_ambiguous_or_negated_request_never_triggers_classification(text, service_item):
    dept = Department(id=UUID(int=5), code="MAT", name="Mắt", status="ACTIVE")
    catalog = AsyncMock()
    catalog.services.return_value = [MedicalService.model_validate(service_item())]
    predict = Mock()
    specialty = Specialty(frozenset(["khám phổi", "khám tim"]), predict)
    result = asyncio.run(resolve(text, Slots(), catalog, [dept], specialty, NOW))
    assert result.question and not result.proposal and not result.department
    predict.assert_not_called()


def test_noi_uses_exact_department_but_asks_for_differently_named_service(service_item):
    dept = Department(id=UUID(int=5), code="NOI", name="Nội tổng quát", status="ACTIVE")
    catalog = AsyncMock()
    item = service_item() | {"name": "Khám tổng quát mẫu", "code": "EXAM_NOI"}
    catalog.services.return_value = [MedicalService.model_validate(item)]
    result = asyncio.run(
        resolve(
            "Tìm lịch khám nội tổng quát ngày mai",
            Slots(),
            catalog,
            [dept],
            Specialty(),
            NOW,
        )
    )
    assert result.department == dept
    assert result.service is None and result.proposal is None


def test_opt_in_through_confirmation_to_checked_handoff(
    bundle, service_item, monkeypatch
):
    service = service_item()
    dept_id = service["departmentId"]
    dept = {"id": dept_id, "code": "MAT", "name": "Mắt", "status": "ACTIVE"}
    doctor = {
        "id": str(uuid4()),
        "displayName": "BS A",
        "departmentId": dept_id,
        "status": "ACTIVE",
    }
    slot = {
        "slotId": str(uuid4()),
        "doctorId": doctor["id"],
        "serviceId": service["id"],
        "startAt": "2027-05-21T15:00:00+07:00",
        "endAt": "2027-05-21T15:30:00+07:00",
        "available": 1,
    }
    dates = []

    def handle(request):
        assert request.method == "GET" and "authorization" not in request.headers
        if request.url.host == "catalog":
            data = {
                "/api/v1/departments": {"items": [dept]},
                "/api/v1/medical-services": {"items": [service]},
                "/api/v1/doctors": {"items": [doctor], "total": 1},
            }[request.url.path]
        else:
            assert (
                request.url.host == "appointment"
                and request.url.path == "/api/v1/slots/available"
            )
            assert request.url.params["serviceId"] == service["id"]
            assert request.url.params["doctorId"] == doctor["id"]
            dates.append(request.url.params["date"])
            data = {"items": [slot]}
        return httpx.Response(
            200, json={"data": data, "meta": {"correlationId": "test"}}
        )

    def client(origin):
        return httpx.AsyncClient(base_url=origin, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(bootstrap, "http_client", client)
    monkeypatch.setattr(bootstrap, "load_faq", lambda *args: None)

    async def run():
        async with AsyncExitStack() as stack:
            runtime = await bootstrap.connect(
                stack, bundle.settings, bundle, SimpleNamespace(version="m3")
            )
            process = runtime.chat.process
            process.now = lambda: NOW
            state = Snapshot(Slots())
            sid = uuid4()

            async def turn(text, version, **extra):
                nonlocal state
                message = Turn(
                    text=text,
                    locale="vi-VN",
                    request_id=uuid4(),
                    context_version=version,
                    **extra,
                )
                decision = await process(
                    state, sid, message, Meta(correlationId="test")
                )
                reply = decision.reply
                state = Snapshot(
                    reply.slots,
                    tuple(reply.cards),
                    decision.pending_department,
                    context=decision.context,
                )
                return reply

            assert (await turn("Tôi bị đau mắt", 0)).action == Action.SAFETY_REDIRECT
            assert (
                await turn("Hãy tìm lịch khám nhãn khoa ngày mai", 1)
            ).action == Action.ASK_CLARIFICATION
            bundle.encode.assert_called_with(["khám nhãn khoa"])
            assert (
                state.pending_department == UUID(dept_id)
                and not state.slots.department_id
            )
            assert (await turn("đồng ý", 2)).action == Action.ASK_MISSING_SLOT
            assert (
                state.slots.department_id == UUID(dept_id)
                and not state.slots.service_id
            )
            assert not dates
            assert (await turn("Tìm lịch khám mắt", 3)).action == Action.PRESENT_OPTIONS
            selected = await turn(
                "Chọn lịch đầu tiên", 4, suggestion_id=state.cards[0].suggestion_id
            )
            assert selected.action == Action.HANDOFF
            assert dates == ["2027-05-21"] * 2

    asyncio.run(run())


@pytest.mark.parametrize(
    "text", ["Bố muốn khám mắt", "Đúng khoa Mắt", "Hãy đặt lịch khám mắt"]
)
def test_accented_booking_does_not_match_negation(text, service_item):
    dept = Department(id=UUID(int=5), code="MAT", name="Mắt", status="ACTIVE")
    catalog = AsyncMock()
    catalog.services.return_value = [MedicalService.model_validate(service_item())]
    result = asyncio.run(resolve(text, Slots(), catalog, [dept], Specialty(), NOW))
    assert result.department == dept and not result.question
