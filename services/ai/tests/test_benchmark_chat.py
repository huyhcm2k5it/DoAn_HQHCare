import asyncio
from collections import Counter

import httpx
import pytest

from training.benchmark_chat import SCRIPT, measure, regression_run
from training.eval_conversations import evaluate
from training.rules import predict_rule


def test_measure_keeps_errors_without_counting_warmups():
    counters = Counter()
    calls = 0

    def handle(request):
        nonlocal calls
        if request.url.path == "/chat/sessions":
            return httpx.Response(201, json={"session_id": "one"})
        i = calls % len(SCRIPT)
        calls += 1
        counters["sql"] += 3_000_000
        counters["http"] += 500_000
        if calls in (5, 25):
            raise httpx.ReadTimeout("test")
        if calls == 30:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "context_version": i + 1,
                "model_version": "demo",
                "action": SCRIPT[i][1],
                "cards": [{"suggestion_id": "sample"}] if i in (0, 4) else [],
            },
        )

    with httpx.Client(
        base_url="http://test", transport=httpx.MockTransport(handle)
    ) as client:
        times, info = measure(client, "demo", counters)
    assert len(times) == 200 and min(times) > 0 and calls == 220
    assert info["status"] == {"200": 198, "transport_error": 1, "503": 1}
    assert info["failed_by_expected_action"] == {"HANDOFF": 2}
    assert info["sql_p95_ms"] == 3 and info["mock_http_p95_ms"] == 0.5


def test_no_independent_claim_or_missing_turns():
    replay = asyncio.run(evaluate(predict_rule))
    args = ("demo", 0.91, 800000000, [100.0] * 200, replay)
    run = regression_run(*args)
    assert not run.independent
    assert sum(c.completed for c in run.cases) == replay["completed"]
    assert "text" not in run.model_dump_json()
    replay["turns"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        regression_run(*args)
