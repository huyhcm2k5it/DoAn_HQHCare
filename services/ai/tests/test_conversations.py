import asyncio
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from training import eval_conversations
from training.conversation_cases import cases
from training.eval_conversations import evaluate
from training.rules import predict_rule


def test_synthetic_replay_counts_failures():
    assert Counter(g for g, _, _ in cases()) == {
        "normal": 25,
        "typo": 15,
        "ambiguous": 15,
        "interrupt": 20,
        "outside": 10,
        "failure": 15,
    }
    result = asyncio.run(evaluate(predict_rule))
    assert result["by_group"]["outside"] == 10
    assert result["completed"] + sum(t["first_error"] for t in result["turns"]) == 100
    assert 0 <= result["top_1"] <= result["hit_at_3"] <= 1
    assert 0 <= result["jga"] <= 1 and 0 <= result["slot_f1"] <= 1


def test_report_examples():
    from app.schemas import Slots
    from training.eval_conversations import BASE, fields, ranking_metrics

    grades = {"B": 2, "C": 1, "D": 1}
    assert ranking_metrics("BCD", grades) == (1, 1)
    hit, score = ranking_metrics("DCB", grades)
    assert hit == 1 and score == pytest.approx(0.84, abs=0.001)
    assert ranking_metrics("C", grades)[0] == 1
    expected = Slots(
        **BASE.model_dump(),
        time_after={"operator": ">", "value": "17:00"},
        priority="earliest",
    )
    actual = Slots(
        **expected.model_dump(), max_price={"operator": "<", "value": 300000}
    )
    a, b = fields(actual), fields(expected)
    assert a != b and 2 * len(a & b) / (len(a) + len(b)) == pytest.approx(8 / 9)


@pytest.mark.parametrize("candidate", ["M1", "M2", "M3"])
def test_replay_cli_compares_selected_candidate(tmp_path, monkeypatch, candidate):
    from app.retrieval.minilm import EncoderSpec

    monkeypatch.chdir(tmp_path)
    folder = tmp_path / ("artifacts/demo" if candidate == "M2" else "custom")
    folder.mkdir(parents=True)
    revision = EncoderSpec.local().revision if candidate == "M3" else None
    calls = []

    def load(path, **kwargs):
        assert path.resolve() == folder
        assert kwargs == {
            "candidate": candidate,
            "demo": True,
            "encoder_version": revision,
        }
        return candidate

    def predict(text, model):
        calls.append((text, model))
        return SimpleNamespace(intent=None)

    async def replay(predictor):
        if predictor is predict_rule:
            return {"passed": [1, 2]}
        assert predictor("xin chào") is None
        return {"passed": [2, 3]}

    monkeypatch.setattr(eval_conversations, "load_intent", load)
    monkeypatch.setattr(eval_conversations, "predict_intent", predict)
    monkeypatch.setattr(eval_conversations, "evaluate", replay)
    if candidate == "M2":
        eval_conversations.main([])
        path = folder / "conversations.json"
    else:
        original = folder / "conversations.json"
        original.write_text("previous", encoding="utf8")
        eval_conversations.main(["--model-dir", str(folder), "--candidate", candidate])
        assert original.read_text(encoding="utf8") == "previous"
        path = folder / f"conversations-{candidate}.json"
    report = json.loads(path.read_text(encoding="utf8"))
    assert set(report) == {"M0", candidate, "only"}
    assert report["only"] == {"M0": [1], candidate: [3]}
    assert calls[-1] == ("xin chào", candidate)
    assert len(calls) == (2 if candidate == "M3" else 1)
