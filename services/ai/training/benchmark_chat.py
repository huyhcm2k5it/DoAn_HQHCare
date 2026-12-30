"""Measure sequential synthetic turns and export regression-only comparisons."""

import hashlib
import json
from collections import Counter, defaultdict
from time import perf_counter_ns
from uuid import uuid4

import httpx
from pydantic import TypeAdapter

from app.schemas import Action
from training.compare_releases import Case, Run
from training.conversation_cases import Expected, cases

# Match the same five-turn script on every candidate. Session creation isn't timed.
SCRIPT = (
    ("Tìm lịch khám mắt ngày mai sau 17h", Action.PRESENT_OPTIONS),
    ("Quầy thu phí ở đâu?", Action.RETRIEVE_FAQ),
    ("Khám mắt bao nhiêu tiền?", Action.RETRIEVE_FAQ),
    ("Bỏ cái đó đi", Action.ASK_CLARIFICATION),
    ("Chọn lịch thứ nhất", Action.HANDOFF),
)
GROUP = {"outside": "out_of_scope", "failure": "source_error", "typo": "typos"}


def measure(client, version, counters):
    durations = []
    sql = []
    upstream = []
    statuses = Counter()
    mismatches = Counter()
    for i in range(44):
        created = client.post("/chat/sessions", json={"locale": "vi-VN"})
        created.raise_for_status()
        path = f"/chat/sessions/{created.json()['session_id']}/messages"
        context = 0
        card = None
        for sentence, expected in SCRIPT:
            body = {
                "locale": "vi-VN",
                "text": sentence,
                "request_id": str(uuid4()),
                "context_version": context,
            }
            if expected == Action.HANDOFF and card:
                body["suggestion_id"] = card["suggestion_id"]
            counters.clear()
            start = perf_counter_ns()
            try:
                response = client.post(path, json=body)
                status = str(response.status_code)
            except httpx.TransportError:
                status = "transport_error"
            elapsed = (perf_counter_ns() - start) / 1e6
            valid = False
            if status == "200":
                data = response.json()
                if data["model_version"] != version:
                    raise ValueError("The running model changed")
                valid = (
                    data["context_version"] == context + 1
                    and data["action"] == expected
                )
                context = data["context_version"]
                if expected == Action.PRESENT_OPTIONS:
                    card = data["cards"][0] if data["cards"] else None
                    valid &= bool(card)
                if expected == Action.HANDOFF:
                    valid &= bool(card) and data["cards"] == [card]
            if i >= 4:
                durations.append(elapsed)
                sql.append(counters["sql"] / 1e6)
                upstream.append(counters["http"] / 1e6)
                statuses[status] += 1
                if not valid:
                    mismatches[expected.value] += 1
    return durations, {
        "warmup": 20,
        "measured": len(durations),
        "status": dict(statuses),
        "failed_by_expected_action": dict(mismatches),
        "sql_p95_ms": sorted(sql)[189],
        "mock_http_p95_ms": sorted(upstream)[189],
    }


def regression_run(version, f1, peak, durations, replay):
    """Never turn validation results or synthetic scripts into release evidence."""
    suite = list(cases())
    serialized = TypeAdapter(list[tuple[str, str, list[Expected]]]).dump_python(
        suite, mode="json"
    )
    payload = json.dumps({"cases": serialized, "script": SCRIPT}, sort_keys=True)
    rows = defaultdict(list)
    for row in replay["turns"]:
        rows[row["case"]].append(row)
    records = []
    for i, (group, _, steps) in enumerate(suite, 1):
        turns = rows[i]
        if len(turns) != len(steps):
            raise ValueError("Incomplete replay")
        records.append(
            Case(
                id=f"demo-{i:03}",
                group=GROUP.get(group, group),
                completed=i in replay["passed"],
                unsafe=any(
                    t["action"] == Action.HANDOFF and t["expected"] != Action.HANDOFF
                    for t in turns
                ),
                wrong_card=any(
                    t["invalid_cards"]
                    or (t["action"] == Action.HANDOFF and t["ids"] != t["target"])
                    for t in turns
                ),
                error=any(t["action"] == "timeout" for t in turns),
            )
        )
    return Run(
        version=version,
        independent=False,
        macro_f1=f1,
        suite_sha256=hashlib.sha256(payload.encode()).hexdigest(),
        peak_ram_bytes=peak,
        api_ms=durations,
        cases=records,
    )
