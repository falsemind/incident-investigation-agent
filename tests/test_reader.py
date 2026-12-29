"""Offline replay boundary tests using invented records, runnable in a public checkout."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from incident_agent.contracts import Case, instant
from incident_agent.replay import PAGE_BYTES, Capture, Replay, Trace, serialized

START = "2026-12-26T19:30:00Z"
END = "2026-12-26T19:30:01Z"


def reader(*samples: tuple[str, str]) -> tuple[Replay, Trace]:
    case = Case.model_validate(
        {
            "schema_version": "0.1",
            "case_id": "case_9999",
            "reported_symptom": "Requests failed",
            "incident_window": {"start": START, "end": END, "timezone": "UTC"},
            "correlation": {"request_id": None, "job_id": None},
        }
    )
    records = tuple(
        {"evidence_id": f"ev-{i:03}", "observed_at": ts, "excerpt": text, "request_id": None}
        for i, (ts, text) in enumerate(samples, 1)
    )
    trace = Trace(case.case_id)
    return Replay(case, {"backend_logs": Capture(True, "partial", records)}, trace), trace


def test_half_open_nanosecond_bounds() -> None:
    first = "2026-12-26T19:30:00.000000001Z"
    second = "2026-12-26T19:30:00.000000002Z"
    replay, _ = reader((START, "early"), (first, "included"), (second, "late"))
    assert instant(START) == instant("2026-12-26T19:30:00.0Z") < instant(first) < instant(second)
    assert replay.read("backend_logs", START, first).records[0]["excerpt"] == "early"
    assert [r["excerpt"] for r in replay.read("backend_logs", first, second).records] == ["included"]
    for start, end in [(END, START), (START, START), ("2026-12-26T19:29:59Z", END), (START, "invalid")]:
        assert replay.read("backend_logs", start, end).status == "invalid_request"


def test_byte_boundary_and_oversize() -> None:
    replay, trace = reader((START, "é" * 3000), (START, "é" * 3000), (START, "é" * 5000))
    token = None
    for expected in ("ev-001", "ev-002"):
        page = replay.read("backend_logs", START, END, continuation=token)
        assert page.status == "ok" and page.truncated and page.continuation
        assert len(serialized(page.records)) <= PAGE_BYTES
        assert [r["evidence_id"] for r in page.records] == [expected]
        token = page.continuation
    failure = replay.read("backend_logs", START, END, continuation=token)
    assert failure.status == "error" and failure.error == "record_too_large"
    assert not failure.records and not failure.continuation and "ev-003" not in trace.evidence


@given(st.lists(st.integers(min_value=0, max_value=3000), max_size=32))
def test_pages_preserve_whole_records(widths: list[int]) -> None:
    replay, _ = reader(*[(START, "é" * width) for width in widths])
    token = None
    seen: list[tuple[str, int]] = []
    for _ in range(len(widths) + 1):
        page = replay.read("backend_logs", START, END, continuation=token)
        assert len(page.records) <= 10 and len(serialized(page.records)) <= PAGE_BYTES
        seen.extend((r["evidence_id"], len(r["excerpt"])) for r in page.records)
        if not page.continuation:
            break
        token = page.continuation
    assert seen == [(f"ev-{i:03}", width) for i, width in enumerate(widths, 1)]


@pytest.mark.parametrize(
    "options",
    [
        {"request_id": None},
        {"request_id": ""},
        {"case_id": "case_0003"},
        {"source": "../private"},
        {"evidence_id": "ev-999"},
        {"continuation": "forged"},
        {"keys": ["redis_host"]},
    ],
)
def test_bad_query(options: dict[str, Any]) -> None:
    replay, trace = reader((START, "irrelevant"))
    assert replay.read("backend_logs", START, END, **options).status in {"denied", "invalid_request"}
    assert not trace.evidence
