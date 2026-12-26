"""Offline checks for Hưng's interface fixtures, never a retrieval benchmark."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from app import schemas
from app.dialogue.dst import update_state
from app.nlu.slots import extract_slots, local_time
from app.reco.explanation import explain
from app.reco.filters import matches_price, matches_time

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "data/chat_samples"
SPEC = json.loads(
    (ROOT.parents[1] / "contracts/http/ai.openapi.json").read_text(encoding="utf-8")
)
FAQ = json.loads((SAMPLES / "faq.json").read_text(encoding="utf-8"))
CASES = json.loads((SAMPLES / "conversation.json").read_text(encoding="utf-8"))
NOW = datetime.fromisoformat("2027-05-20T12:00:00+07:00")


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_wire_payloads(case):
    sid = CASES[0]["response"]["session_id"]
    path = case["path"].replace(sid, "{id}")
    assert case["method"] == "POST"
    operation = SPEC["paths"][path]["post"]
    for media, payload in (
        (operation["requestBody"], case["body"]),
        (operation["responses"][str(case["status"])], case["response"]),
    ):
        schema = media["content"]["application/json"]["schema"]
        Draft202012Validator(
            {**schema, "components": SPEC["components"]}, format_checker=FormatChecker()
        ).validate(payload)
        model = getattr(schemas, schema["$ref"].split("/")[-1])
        model.model_validate(payload)


def test_draft_provenance_and_paperwork():
    assert len({item["id"] for item in FAQ}) == len(FAQ) == 4
    assert {item["group"] for item in FAQ} == {
        "preparation",
        "check_in",
        "location",
        "queue",
    }
    facility = CASES[1]["response"]["cards"][0]["facility"]
    for item in FAQ:
        assert item["status"] == "needs_review" and item["source"] == "ai_draft_hung"
        assert item["facility"] == facility
        assert item["source_type"] in {"project", "simulated"}
        assert item["source_ref"].startswith(
            "BRD " if item["source_type"] == "project" else "Mô phỏng "
        )
        assert datetime.fromisoformat(item["valid_from"]) <= NOW
        assert NOW < datetime.fromisoformat(item["valid_to"])
    papers = next(item for item in FAQ if item["id"] == "SAMPLE-PAPERS")
    reply = CASES[2]["response"]
    assert CASES[2]["body"]["text"] == papers["question"]
    assert reply["intent"] == papers["intent"]
    assert reply["action"] == "RETRIEVE_FAQ"
    assert papers["answer"] in reply["message"]
    assert papers["source_ref"] in reply["message"]


def test_session_and_review_only_feedback():
    session = CASES[0]["response"]
    assert NOW < datetime.fromisoformat(session["expires_at"])
    turns = CASES[1:-1]
    assert len({t["body"]["request_id"] for t in turns}) == len(turns)
    assert len({t["response"]["message_id"] for t in turns}) == len(turns)
    for version, turn in enumerate(turns):
        reply = turn["response"]
        assert turn["path"] == f"/chat/sessions/{session['session_id']}/messages"
        assert reply["session_id"] == session["session_id"]
        assert turn["body"]["context_version"] == version
        assert reply["context_version"] == version + 1
    feedback = CASES[-1]["body"]
    assert feedback["message_id"] == CASES[2]["response"]["message_id"]
    assert feedback["consent_to_review"] and not feedback["consent_to_train"]


def test_interruption_reranking_and_handoff():
    find, faq, update, reason, select = [
        schemas.Reply.model_validate(case["response"]) for case in CASES[1:-1]
    ]
    assert faq.slots == find.slots
    patch = extract_slots(CASES[3]["body"]["text"], intent=update.intent, now=NOW)
    changed = update_state(faq.slots, update.intent, patch)
    assert changed.invalidate_cards and changed.slots == update.slots
    assert update.slots.max_price is None
    assert reason.slots == update.slots
    assert reason.message == explain(CASES[4]["body"]["text"], update.cards, NOW)
    for reply in (find, update, select):
        assert "Chưa giữ chỗ" in reply.message
        for card in reply.cards:
            assert card.department_id == reply.slots.department_id
            assert card.service_id == reply.slots.service_id
            assert matches_time(local_time(card.start_at), reply.slots)
            assert matches_price(card.price, reply.slots)
    assert [c.start_at.strftime("%H:%M") for c in update.cards] == [
        "17:15",
        "17:30",
        "18:00",
    ]
    assert [c.price for c in update.cards] == [300000, 280000, 250000]
    assert not matches_price(300000, find.slots)
    assert not matches_time(update.cards[0].start_at.replace(minute=0), find.slots)
    assert [c.slot_id for c in find.cards] == [c.slot_id for c in update.cards[1:]]
    assert {c.suggestion_id for c in find.cards}.isdisjoint(
        c.suggestion_id for c in update.cards
    )
    assert select.action == "HANDOFF" and select.slots.selection_index == 2
    assert select.cards == [update.cards[1]]
    assert CASES[5]["body"]["suggestion_id"] == str(select.cards[0].suggestion_id)
