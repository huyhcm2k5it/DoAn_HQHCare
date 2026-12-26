"""IA-010 contract tests using a local mock transport and actual ASGI routes."""

from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.api import feedback
from app.api.auth import Identity
from app.api.chat import ChatService
from app.db.sessions import ChatError
from app.main import create_app
from app.schemas import Receipt

pytestmark = pytest.mark.anyio
OWNER = uuid4()
MESSAGE = uuid4()
BODY = {"message_id": str(MESSAGE), "rating": "HELPFUL", "consent_to_review": False}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    requests, records = [], []

    def identity(request):
        assert request.method == "GET" and request.url.path == "/api/v1/auth/session"
        assert "x-role" not in request.headers and "x-user-id" not in request.headers
        token = request.headers["authorization"].removeprefix("Bearer ")
        requests.append(token)
        if token == "timeout":
            raise httpx.ReadTimeout("sensitive detail")
        if token.isdigit():
            return httpx.Response(int(token))
        payload = {
            "userId": str(OWNER),
            "actorType": "PATIENT" if token == "patient" else "STAFF",
            "capabilities": [
                {
                    "capability": "ADMIN",
                    "scopeKey": "unit" if token == "limited" else "GLOBAL",
                    "enabled": token != "disabled",
                }
            ],
            "expiresAt": "2099-01-01T00:00:00Z",
        }
        if token == "expired":
            payload["expiresAt"] = "2000-01-01T00:00:00Z"
        if token == "bad":
            payload["userId"] = "invalid"
        return httpx.Response(
            200, json={"data": payload, "meta": {"correlationId": "test"}}
        )

    def record(owner, body):
        if owner != OWNER or body.message_id != MESSAGE:
            raise ChatError(404, "MESSAGE_NOT_FOUND")
        records.append((owner, body))

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(identity), base_url="http://identity.test"
    ) as upstream:
        auth = Identity(upstream)
        app = create_app(
            chat_service=ChatService(None, auth.verify_patient, None),
            verify_actor=auth.verify_actor,
            registry=SimpleNamespace(list_models=list),
        )
        feedback.install(app, SimpleNamespace(record=record))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://ai.test"
        ) as api:
            yield api, requests, records


@pytest.mark.parametrize(
    "token,chat,admin",
    [
        ("", 401, 401),
        ("401", 401, 401),
        ("expired", 401, 401),
        ("403", 403, 403),
        ("patient", 201, 403),
        ("staff", 403, 200),
        ("disabled", 403, 403),
        ("limited", 403, 403),
        ("503", 503, 503),
        ("timeout", 503, 503),
        ("bad", 503, 503),
        ("302", 503, 503),
    ],
)
async def test_ia010_and_permissions(client, token, chat, admin):
    api, calls, records = client
    headers = {"X-Role": "ADMIN", "X-User-Id": str(uuid4())}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = await api.post("/chat/feedback", headers=headers, json=BODY)
    assert response.status_code == chat
    assert "sensitive detail" not in response.text
    assert (await api.get("/admin/models", headers=headers)).status_code == admin
    assert calls == ([token, token] if token else [])
    if token == "patient":
        assert records[0][0] == OWNER
        assert Receipt.model_validate(response.json()).status == "RECORDED"
    else:
        assert records == []


async def test_feedback_consent_and_ownership(client):
    api, _, records = client
    api.headers["Authorization"] = "Bearer patient"
    path = "/chat/feedback"
    for invalid in [
        {"correction": "abc"},
        {"consent_to_train": True},
        {"owner_id": str(OWNER)},
        {"consent_to_review": True, "correction": "a" * 501},
    ]:
        assert (await api.post(path, json=BODY | invalid)).status_code == 422
    assert (
        await api.post(path, json=BODY | {"message_id": str(uuid4())})
    ).status_code == 404
    assert not records
    response = await api.post(
        path, json=BODY | {"correction": "a" * 500, "consent_to_review": True}
    )
    assert response.status_code == 201
    assert Receipt.model_validate(response.json()).status == "PENDING_REVIEW"
    assert not records[0][1].consent_to_train
