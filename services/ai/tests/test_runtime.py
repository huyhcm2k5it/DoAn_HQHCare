"""Exercise the actual application lifespan, registry, session store and FAQ index."""

import asyncio
import json
import os
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter_ns
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event, text

from alembic import command
from app import bootstrap
from app.main import create_app
from app.ml.registry import Dependencies, Registry
from app.nlu.slots import VIETNAM
from app.retrieval.decision import Thresholds
from app.retrieval.faq import BM25Index
from app.retrieval.source import FAQSource
from app.settings import Settings
from training.lock_intent import lock
from training.manage_faq import ApprovedItem, import_approved


def settings(**options):
    return Settings(
        **(
            {
                "rules_version": "rules1",
                "faq_version": "faq1",
                "facility_code": "A",
                "facility_name": "Cơ sở A",
                "identity_url": "http://identity",
                "catalog_url": "http://catalog",
                "appointment_url": "http://appointment",
                "encoder_version": "",
            }
            | options
        )
    )


def test_routes_and_incomplete_startup(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app(settings())
    assert set(app.openapi()["paths"]) == {
        "/chat/sessions",
        "/chat/sessions/{id}/messages",
        "/chat/feedback",
        "/ai/health",
        "/admin/models",
    }
    with TestClient(app) as api:
        assert api.get("/ai/health").status_code == 503
        body = {
            "message_id": str(uuid4()),
            "rating": "HELPFUL",
            "consent_to_review": False,
        }
        assert api.post("/chat/feedback", json=body).status_code == 401
        api.headers["Authorization"] = "Bearer patient"
        assert api.post("/chat/feedback", json=body).status_code == 503
        assert api.post("/chat/sessions", json={"locale": "vi-VN"}).status_code == 503


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "ftp://host",
        "http://user:secret@host",
        "http://identity/redirect",
        "http://x?a=1",
    ],
)
def test_refuse_invalid_http_origins(origin):
    with pytest.raises(ValueError):
        bootstrap.http_client(origin)


def test_no_implicit_faq_thresholds_or_encoder_fallback(tmp_path):
    folder = tmp_path / "faq/faq1"
    folder.mkdir(parents=True)
    registry = SimpleNamespace(root=tmp_path)
    model = SimpleNamespace(name="M3", version="V1")
    with pytest.raises(FileNotFoundError):
        bootstrap.load_faq(registry, settings(), model)
    path = folder / "thresholds.json"
    for name, reason in [("another", "profile"), ("faq1", "revision")]:
        path.write_text(
            Thresholds(
                method="bm25", faq_version=name, min_score=1, min_gap=0.1
            ).model_dump_json()
        )
        with pytest.raises(ValueError, match=reason):
            bootstrap.load_faq(registry, settings(encoder_version="other"), model)


def migrate(isolated_db):
    with isolated_db.begin() as conn:
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "head")


@pytest.fixture
def deployed(isolated_db, team_run):
    source, evidence, _ = team_run
    migrate(isolated_db)
    for name, stats in evidence["models"].items():
        stats["safety_passed"] = name == "M1"
    assert lock(source, evidence) == "M1"
    registry = Registry(isolated_db, source / "releases")
    deps = Dependencies("rules1", "faq1")
    registry.publish(source, "release-6", "fixture", deps)
    registry.activate("release-6", deps)
    prepare_faq(registry)
    return registry


def prepare_faq(registry):
    isolated_db = registry.engine
    now = datetime.now(UTC) - timedelta(days=1)
    items = [
        ApprovedItem(
            faq_code=f"F{i}",
            group_code="desk",
            facility_code="A",
            version_id=uuid4(),
            version_no=1,
            draft_source="fixture",
            question=q,
            answer=a,
            source_ref="simulated:test",
            status="APPROVED",
            approved_by=uuid4(),
            approved_at=now,
            valid_from=now,
        )
        for i, (q, a) in enumerate(
            [
                ("Quầy thu phí ở đâu?", "Sảnh đông."),
                ("Quầy tiếp đón ở đâu?", "Sảnh tây."),
            ],
            1,
        )
    ]
    assert import_approved(isolated_db, items) == 2
    folder = registry.root / "faq/faq1"
    folder.mkdir(parents=True)
    index = BM25Index.build("faq1", FAQSource(isolated_db).snapshot("A"))
    (folder / "bm25.json").write_text(index.model_dump_json(), encoding="utf-8")
    profile = Thresholds(
        method="bm25", faq_version="faq1", min_score=0.05, min_gap=0.05
    )
    (folder / "thresholds.json").write_text(profile.model_dump_json(), encoding="utf-8")


@pytest.fixture
def upstream(monkeypatch, service_item):
    clients = []
    calls = []
    down = set()
    owner = {"patient": str(uuid4()), "other": str(uuid4()), "staff": str(uuid4())}
    doctor, department, service = (str(UUID(int=i)) for i in (6, 5, 7))
    slot = str(uuid4())
    price = service_item()
    price["price"].update(effectiveFrom="2020-01-01T00:00:00Z", effectiveTo=None)

    def handler(request):
        host, path = request.url.host, request.url.path
        calls.append((host, path))
        assert request.method == "GET"
        if host in down:
            raise httpx.ReadTimeout("upstream unavailable")
        if path == "/api/v1/auth/session":
            assert host == "identity"
            token = request.headers["authorization"].removeprefix("Bearer ")
            if token not in owner:
                return httpx.Response(401)
            data = {
                "userId": owner[token],
                "actorType": "STAFF" if token == "staff" else "PATIENT",
                "capabilities": [
                    {"capability": "ADMIN", "scopeKey": "GLOBAL", "enabled": True}
                ],
                "expiresAt": "2099-01-01T00:00:00Z",
            }
        else:
            assert "authorization" not in request.headers
            if path == "/health/ready":
                return httpx.Response(200)
            assert request.headers["x-correlation-id"]
            if host == "catalog":
                data = {
                    "/api/v1/departments": {
                        "items": [
                            {
                                "id": department,
                                "code": "MAT",
                                "name": "Mắt",
                                "status": "ACTIVE",
                            }
                        ]
                    },
                    "/api/v1/medical-services": {"items": [price]},
                    "/api/v1/doctors": {
                        "total": 1,
                        "items": [
                            {
                                "id": doctor,
                                "departmentId": department,
                                "displayName": "Bác sĩ A",
                                "status": "ACTIVE",
                            }
                        ],
                    },
                }[path]
            else:
                assert host == "appointment" and path == "/api/v1/slots/available"
                day = request.url.params["date"]
                data = {
                    "items": [
                        {
                            "slotId": slot,
                            "doctorId": doctor,
                            "serviceId": service,
                            "startAt": day + "T17:15:00+07:00",
                            "endAt": day + "T17:30:00+07:00",
                            "available": 1,
                        }
                    ]
                }
        return httpx.Response(
            200, json={"data": data, "meta": {"correlationId": "test"}}
        )

    def client(origin):
        http = httpx.AsyncClient(
            base_url=origin, transport=httpx.MockTransport(handler)
        )
        clients.append(http)
        return http

    monkeypatch.setattr(bootstrap, "http_client", client)
    return SimpleNamespace(
        clients=clients, calls=calls, down=down, price=price, slot=slot
    )


@pytest.mark.skipif(
    not (os.getenv("AI_DEMO_CANDIDATE") or os.getenv("AI_TEAM_CANDIDATE")),
    reason="Run one synthetic API benchmark in a fresh process",
)
@pytest.mark.parametrize("isolated_db", ["local_pool"], indirect=True)
def test_benchmark_chat(isolated_db, upstream, tmp_path, monkeypatch):
    from app.nlu.intent import load_intent, predict_intent
    from app.retrieval.minilm import EncoderSpec
    from training.benchmark import peak_rss_mib
    from training.benchmark_chat import measure, regression_run
    from training.eval_conversations import evaluate
    from training.prepare import digest

    team = os.getenv("AI_TEAM_CANDIDATE")
    if team:
        from training.split import development_data

        assert not os.getenv("AI_DEMO_CANDIDATE")
        root = Path(os.getenv("AI_TEAM_MODEL_DIR", "artifacts/team"))
        development_data(root, demo=False)
    else:
        root = Path(os.getenv("AI_DEMO_MODEL_DIR", "artifacts/intent-v1"))
    name = team or os.environ["AI_DEMO_CANDIDATE"]
    assert name in ("M1", "M2", "M3")
    dest = root / "api"
    dest.mkdir(exist_ok=True)
    revision = EncoderSpec.local().revision if name == "M3" else None
    validation = root / "tuned/validation.json"
    source = "team" if team else "demo"
    version = f"{source}-{name}-{digest(validation)[:10]}"
    model = replace(
        load_intent(root, candidate=name, demo=not team, encoder_version=revision),
        version=version,
    )
    registry = Registry(isolated_db, tmp_path / "releases")
    migrate(isolated_db)
    prepare_faq(registry)
    # Inject the candidate in this test only. Never publish to the real registry.
    monkeypatch.setattr(registry, "load", lambda deps: model)
    counters = Counter()

    def sql_start(conn, cursor, statement, parameters, context, many):
        context.start_ns = perf_counter_ns()

    def sql_end(conn, cursor, statement, parameters, context, many):
        counters["sql"] += perf_counter_ns() - context.start_ns

    async def http_start(request):
        request.extensions["start_ns"] = perf_counter_ns()

    async def http_end(response):
        counters["http"] += perf_counter_ns() - response.request.extensions["start_ns"]

    app = create_app(settings(encoder_version=revision or ""), registry=registry)
    with TestClient(app, raise_server_exceptions=False) as api:
        assert app.state.intent_model is model
        api.headers["Authorization"] = "Bearer patient"
        for client in upstream.clients:
            client.event_hooks["request"].append(http_start)
            client.event_hooks["response"].append(http_end)
        event.listen(isolated_db, "before_cursor_execute", sql_start)
        event.listen(isolated_db, "after_cursor_execute", sql_end)
        try:
            durations, details = measure(api, version, counters)
            peak = int(peak_rss_mib() * 1024**2)
        finally:
            event.remove(isolated_db, "before_cursor_execute", sql_start)
            event.remove(isolated_db, "after_cursor_execute", sql_end)

    replay = asyncio.run(evaluate(lambda query: predict_intent(query, model).intent))
    score = json.loads(validation.read_bytes())["tuning"][name]["with_clarification"][
        "macro_f1"
    ]
    run = regression_run(version, score, peak, durations, replay)
    details.update(
        validation_sha256=digest(validation),
        mode="synthetic-validation",
        model_source=source,
        api_p95_ms=sorted(durations)[189],
        peak_ram_bytes=peak,
        completed=replay["completed"],
        invalid_cards=replay["invalid_cards"],
    )
    (dest / f"{name}.json").write_text(run.model_dump_json(indent=2), encoding="utf8")
    (dest / f"{name}-details.json").write_text(
        json.dumps(details, indent=2), encoding="utf8"
    )
    print(version, details)
    assert details["status"] == {"200": 200}
    assert not details["failed_by_expected_action"]


def test_release_to_handoff_and_feedback(deployed, upstream):
    app = create_app(settings(), registry=deployed)
    with TestClient(app) as api:
        assert api.get("/ai/health").status_code == 200
        assert len(upstream.clients) == 3
        for host in ("identity", "appointment", "catalog"):
            upstream.down.add(host)
            assert api.get("/ai/health").status_code == 503
            upstream.down.clear()
        assert api.get("/ai/health").status_code == 200
        api.headers["Authorization"] = "Bearer staff"
        assert api.get("/admin/models").json()["items"][0]["version"] == "release-6"
        assert api.post("/chat/sessions", json={"locale": "vi-VN"}).status_code == 403
        api.headers["Authorization"] = "Bearer patient"
        assert api.get("/admin/models").status_code == 403
        created = api.post("/chat/sessions", json={"locale": "vi-VN"})
        assert created.status_code == 201
        path = "/chat/sessions/" + created.json()["session_id"] + "/messages"

        def turn(version, utterance, **extra):
            body = {
                "locale": "vi-VN",
                "text": utterance,
                "request_id": str(uuid4()),
                "context_version": version,
                **extra,
            }
            result = api.post(path, json=body)
            assert result.status_code == 200, result.text
            assert result.json()["context_version"] == version + 1
            assert result.json()["model_version"] == "release-6"
            assert api.post(path, json=body).json() == result.json()
            return result.json()

        first = turn(0, "Tìm lịch khám mắt ngày mai sau 17h")
        assert first["action"] == "PRESENT_OPTIONS", first
        assert (
            first["slots"]["date"]
            == (datetime.now(VIETNAM).date() + timedelta(days=1)).isoformat()
        )
        card = first["cards"][0]
        assert card["slot_id"] == upstream.slot and card["facility"] == "Cơ sở A"
        assert turn(1, "Ko chọn lịch thứ nhất")["action"] == "ASK_CLARIFICATION"
        for i, question in enumerate(("Bỏ cái đó đi", "Đừng xóa điều kiện giờ"), 2):
            clarification = turn(i, question)
            assert clarification["action"] == "ASK_CLARIFICATION"
            assert clarification["slots"] == first["slots"]
        picked = turn(4, "Chọn lịch thứ nhất", suggestion_id=card["suggestion_id"])
        assert picked["action"] == "HANDOFF" and picked["cards"] == [card]
        assert upstream.calls.count(("appointment", "/api/v1/slots/available")) == 2
        feedback = {
            "message_id": picked["message_id"],
            "rating": "HELPFUL",
            "consent_to_review": False,
        }
        for _ in range(2):
            assert api.post("/chat/feedback", json=feedback).status_code == 201
        api.headers["Authorization"] = "Bearer other"
        assert api.post("/chat/feedback", json=feedback).status_code == 404
        with deployed.engine.begin() as conn:
            assert conn.scalar(text("SELECT count(*) FROM chat_feedback")) == 1
            conn.execute(text("UPDATE model_versions SET active=false"))
        assert api.get("/ai/health").status_code == 503
    assert all(c.is_closed for c in upstream.clients)
    assert (
        app.state.chat is None
        and app.state.feedback is None
        and app.state.intent_model is None
    )
    assert deployed.list_models()


def test_faq_context_survives_db_roundtrip_and_clears(deployed, upstream):
    with TestClient(create_app(settings(), registry=deployed)) as api:
        api.headers["Authorization"] = "Bearer patient"
        session = api.post("/chat/sessions", json={"locale": "vi-VN"}).json()
        path = "/chat/sessions/" + session["session_id"] + "/messages"
        for ver, query in enumerate(("quầy", "thu phí")):
            response = api.post(
                path,
                json={
                    "locale": "vi-VN",
                    # The fixture classifier knows ASK_LOCATION, but the second
                    # turn has no known features and must use the pending topics.
                    "text": "ASK_LOCATION 12 " + query if ver == 0 else query,
                    "request_id": str(uuid4()),
                    "context_version": ver,
                },
            )
            assert response.status_code == 200
            data = response.json()
            assert data["action"] == (
                "ASK_CLARIFICATION" if ver == 0 else "RETRIEVE_FAQ"
            ), data
            with deployed.engine.connect() as conn:
                context = conn.scalar(
                    text("SELECT dialogue_context FROM chat_session_slots")
                )
                assert ("faq" in context) == (ver == 0)
        assert "Sảnh đông" in data["message"]


def test_price_change_prevents_handoff_and_stale_faq_fails_health(deployed, upstream):
    with TestClient(create_app(settings(), registry=deployed)) as api:
        api.headers["Authorization"] = "Bearer patient"
        session = api.post("/chat/sessions", json={"locale": "vi-VN"}).json()
        path = "/chat/sessions/" + session["session_id"] + "/messages"
        first = api.post(
            path,
            json={
                "text": "Tìm lịch khám mắt ngày mai",
                "request_id": str(uuid4()),
                "locale": "vi-VN",
                "context_version": 0,
            },
        ).json()
        card = first["cards"][0]
        upstream.price["price"]["amountVnd"] += 10000
        result = api.post(
            path,
            json={
                "text": "Chọn lịch thứ nhất",
                "request_id": str(uuid4()),
                "locale": "vi-VN",
                "context_version": 1,
                "suggestion_id": card["suggestion_id"],
            },
        )
        assert result.status_code == 409
        assert result.json()["error"]["code"] == "STALE_SUGGESTION"
        with deployed.engine.begin() as conn:
            assert conn.scalar(text("SELECT count(*) FROM chat_messages")) == 1
            conn.execute(text("UPDATE faq_versions SET answer = 'changed'"))
        assert api.get("/ai/health").status_code == 503


def test_partial_startup_closes_owned_resources(monkeypatch):
    from unittest.mock import Mock

    owned = Mock()
    owned.load.return_value = SimpleNamespace(version="V1", name="M1")
    monkeypatch.setattr("app.main.from_environment", lambda: owned)
    monkeypatch.setattr(bootstrap, "load_faq", lambda *args: Mock())
    client = bootstrap.http_client("http://identity")

    def fail_second(origin):
        if origin == "http://identity":
            return client
        raise ValueError("invalid origin")

    monkeypatch.setattr(bootstrap, "http_client", fail_second)
    app = create_app(settings())
    with TestClient(app) as api:
        assert client.is_closed
        assert app.state.chat is None and app.state.registry is None
        assert api.get("/ai/health").status_code == 503
        assert (
            api.post(
                "/chat/sessions",
                json={"locale": "vi-VN"},
                headers={"Authorization": "Bearer patient"},
            ).status_code
            == 503
        )
    owned.engine.dispose.assert_called_once()


def test_pinned_model_keeps_readiness_without_changing_shared_active(
    deployed, upstream
):
    configured = settings(intent_version="release-6")
    with TestClient(create_app(configured, registry=deployed)) as api:
        assert api.get("/ai/health").status_code == 200
        with deployed.engine.begin() as conn:
            conn.execute(text("UPDATE model_versions SET active=false"))
        assert api.get("/ai/health").status_code == 200
        with deployed.engine.connect() as conn:
            assert not conn.scalar(
                text("SELECT count(*) FROM model_versions WHERE active")
            )
