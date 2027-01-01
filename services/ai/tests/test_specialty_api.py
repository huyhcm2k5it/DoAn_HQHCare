"""API/session integration with PostgreSQL and explicitly synthetic navigation."""

from dataclasses import replace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from test_specialty_navigation import chat
from test_specialty_navigation import policy as policy  # noqa: PLC0414

from app.api.chat import ChatService
from app.db.sessions import Sessions
from app.main import create_app
from training.reset_specialty_context import expire


def test_navigation_persists_replays_and_rolls_back(chat_db, policy):
    c = chat(policy)
    owner = uuid4()

    async def verify(_):
        return owner

    app = create_app(chat_service=ChatService(Sessions(chat_db), verify, c.process))
    with TestClient(app) as api:
        api.headers["Authorization"] = "Bearer synthetic-test"
        sid = api.post("/chat/sessions", json={"locale": "vi-VN"}).json()["session_id"]
        url = f"/chat/sessions/{sid}/messages"

        def send(t, version):
            body = {
                "text": t,
                "context_version": version,
                "request_id": str(uuid4()),
                "locale": "vi-VN",
            }
            result = api.post(url, json=body)
            assert result.status_code == 200, result.text
            assert api.post(url, json=body).json() == result.json()
            return result.json()

        r = send("tôi bị vấn đề mẫu beta", 0)
        assert r["action"] == "ASK_CLARIFICATION" and r["intent"] is None
        with chat_db.connect() as conn:
            data = conn.scalar(
                text(
                    "SELECT dialogue_context FROM chat_session_slots WHERE session_id=:sid"
                ),
                {"sid": sid},
            )
            assert data["navigation"]["route_id"] == "synthetic-question"
        r = send("mẫu một", 1)
        assert r["action"] == "ASK_CLARIFICATION" and not r["cards"]
        # Withdrawal between suggestion and confirmation is enforced after reload from DB.
        c.process.specialty = replace(c.process.specialty, policy_loader=lambda _: None)
        r = send("đồng ý", 2)
        assert r["action"] == "SAFETY_REDIRECT" and not r["slots"].get("department_id")
        c.process.specialty = replace(
            c.process.specialty, policy_loader=lambda _: policy
        )
        send("tôi bị vấn đề mẫu beta", 3)
        assert expire(chat_db) == 1
        assert expire(chat_db, apply=True) == 1
        assert expire(chat_db, apply=True) == 0
        r = api.post(
            url,
            json={
                "text": "mẫu một",
                "context_version": 4,
                "request_id": str(uuid4()),
                "locale": "vi-VN",
            },
        )
        assert r.status_code == 404
        with chat_db.connect() as conn:
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM chat_messages WHERE session_id=:sid"),
                    {"sid": sid},
                )
                == 4
            )


def test_bootstrap_checks_v3_and_preserves_v2(tmp_path, monkeypatch):
    import hashlib
    import json
    import sys
    from types import ModuleType, SimpleNamespace

    import numpy as np

    from app.bootstrap import load_specialty
    from app.nlu.specialty_model import LABELS, SpecialtyModel
    from app.retrieval.minilm import EncoderSpec
    from app.settings import Settings

    encoder = ModuleType("app.ml.encoder")
    encoder.encode = lambda t: np.eye(384)[[0] * len(t)]
    encoder.token_lengths = lambda t: [5] * len(t)
    monkeypatch.setitem(sys.modules, "app.ml.encoder", encoder)
    folder = tmp_path / "specialty/unit-v3"
    folder.mkdir(parents=True)
    model = SpecialtyModel(
        encoder=EncoderSpec.local().revision,
        labels=LABELS,
        weights=np.eye(len(LABELS), 384).tolist(),
        bias=[0.0] * len(LABELS),
        center=[0.0] * 384,
        accents={},
        c=1,
        minimum=0,
        margin=0.2,
        dataset="a" * 64,
    )
    (folder / "specialty-model.json").write_text(
        model.model_dump_json(), encoding="utf8"
    )
    manifest = {
        "schema_version": "specialty-release-v3",
        "release": "unit-v3",
        "model_sha256": hashlib.sha256(
            (folder / "specialty-model.json").read_bytes()
        ).hexdigest(),
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    settings = Settings(specialty_version="unit-v3", encoder_version=model.encoder)
    reg = SimpleNamespace(root=tmp_path)
    specialty = load_specialty(reg, settings)
    assert specialty.expanded and not specialty.symptoms_enabled
    assert specialty.decide("kiểm tra").status == "CLARIFY"
    manifest["model_sha256"] = "bad"
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    assert not load_specialty(reg, settings).classifier
    assert not load_specialty(reg, Settings()).classifier
