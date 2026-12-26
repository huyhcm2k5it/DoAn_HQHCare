from types import SimpleNamespace

import pytest

from training.benchmark_encoder import memory_snapshot, summarize


def test_p95_is_190th_of_200_sorted_calls():
    rows = [{"ms": value, "error": None} for value in range(200, 0, -1)]
    summary = summarize(rows)

    assert summary["calls"] == 200
    assert summary["errors"] == 0
    assert summary["p50_ms"] == 100.5
    assert summary["p95_ms"] == 190


def test_failed_call_times_are_included():
    rows = [{"ms": 1, "error": None} for _ in range(180)]
    rows += [{"ms": 100, "error": "TimeoutError"} for _ in range(20)]
    summary = summarize(rows)

    assert summary["errors"] == 20
    assert summary["p95_ms"] == 100
    assert summary["successful_sentences_per_second"] == pytest.approx(180000 / 2180)


def test_no_measurements_are_rejected():
    with pytest.raises(ValueError, match="At least one"):
        summarize([])


def test_memory_snapshot_keeps_current_and_peak_separate():
    process = SimpleNamespace(
        memory_info=lambda: SimpleNamespace(rss=100, peak_wset=300)
    )

    snapshot = memory_snapshot(process)

    assert snapshot["rss_bytes"] == 100
    assert snapshot["peak_working_set_bytes"] == 300


def test_memory_snapshot_without_windows_peak():
    process = SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=100))

    snapshot = memory_snapshot(process)

    assert snapshot["rss_bytes"] == 100
    assert snapshot["peak_working_set_bytes"] is None
