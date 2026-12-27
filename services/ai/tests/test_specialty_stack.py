"""Opt-in real M3 + SVM 2 against local Catalog and Appointment. No booking calls."""

import asyncio
import os
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.api.chat import ChatService
from app.bootstrap import load_specialty
from app.db.sessions import Sessions
from app.dialogue.runtime import dialogue
from app.main import create_app
from app.nlu.intent import load_intent
from app.retrieval.minilm import EncoderSpec
from app.settings import Settings
from training.intent_v1 import OUTPUT
from training.prepare_specialty import RELEASE


@pytest.mark.skipif(
    not os.getenv("AI_TEST_SPECIALTY_DAY"),
    reason="needs local MAT slot and trained M3 + SVM 2",
)
def test_local_specialty_handoff(chat_db):
    day = os.environ["AI_TEST_SPECIALTY_DAY"]
    at = datetime.fromisoformat(day + "T12:00:00+07:00") - timedelta(days=1)
    revision = EncoderSpec.local().revision
    model = load_intent(OUTPUT, candidate="M3", demo=True, encoder_version=revision)
    specialty = load_specialty(
        SimpleNamespace(root=RELEASE.parents[1]),
        Settings(encoder_version=revision, specialty_version="v2"),
    )
    assert specialty.classifier and specialty.classifier("khám nhãn khoa") == "MAT"
    user = uuid4()

    async def verify(_):
        return user

    def local(port):
        return httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False)

    async def run():
        async with (
            local(int(os.environ.get("AI_TEST_CATALOG_PORT", "19131"))) as catalog,
            local(int(os.environ.get("AI_TEST_APPOINTMENT_PORT", "19132"))) as ap,
        ):
            process = dialogue(
                model, "M3-local", catalog, ap, "Local MAT", specialty=specialty
            )
            process.now = lambda: at
            app = create_app(
                chat_service=ChatService(Sessions(chat_db), verify, process)
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://ai.test",
                headers={"Authorization": "Bearer synthetic-test"},
            ) as client:
                start = await client.post("/chat/sessions", json={"locale": "vi-VN"})
                assert start.status_code == 201, start.text
                url = "/chat/sessions/" + start.json()["session_id"] + "/messages"

                async def turn(version, text, **options):
                    response = await client.post(
                        url,
                        json={
                            "request_id": str(uuid4()),
                            "locale": "vi-VN",
                            "context_version": version,
                            "text": text,
                            **options,
                        },
                    )
                    assert response.status_code == 200, response.text
                    return response.json()

                first = await turn(0, "Tìm lịch khám nhãn khoa ngày mai")
                assert (
                    first["action"] == "ASK_CLARIFICATION" and "Mắt" in first["message"]
                ), first
                assert not first["slots"].get("department_id")
                confirm = await turn(1, "Đồng ý")
                assert (
                    confirm["action"] == "ASK_MISSING_SLOT"
                    and confirm["slots"]["department_id"]
                ), confirm
                search = await turn(2, "Tìm lịch khám mắt")
                assert search["action"] == "PRESENT_OPTIONS" and search["cards"], search
                card = search["cards"][0]
                assert card["department_id"] == confirm["slots"]["department_id"]
                assert card["price"] == 280000
                chosen = await turn(
                    3, "Chọn lịch đầu tiên", suggestion_id=card["suggestion_id"]
                )
                assert chosen["action"] == "HANDOFF" and chosen["cards"] == [card], (
                    chosen
                )

                # A separate session on the following empty day must never reuse the old card.
                empty = await client.post("/chat/sessions", json={"locale": "vi-VN"})
                url = "/chat/sessions/" + empty.json()["session_id"] + "/messages"
                no_slots = await turn(
                    0, f"Tìm lịch khám mắt ngày {at + timedelta(days=2):%d/%m/%Y}"
                )
                assert no_slots["action"] == "NO_MATCH" and not no_slots["cards"], (
                    no_slots
                )

    asyncio.run(run())
