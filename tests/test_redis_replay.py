"""Replay the selector's three approved development views, without inference."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from evaluations.knowledge import deliver
from evaluations.replay import HEADERS, Bundle
from incident_agent.contracts import SOURCES, instant
from incident_agent.replay import PAGE_BYTES, Record, Replay, serialized

RESTRICTED, FULL, HEALTHY = "case_0002", "case_0003", "case_0004"
ROUTE = "/api/v1/collection/import-sessions/active"


def read_all(replay: Replay, source: str, **filters: Any) -> list[Record]:
    window = replay.case.incident_window
    records = []
    token = None
    for _ in range(50):
        page = replay.read(source, window.start, window.end, continuation=token, **filters)
        assert len(page.records) <= 10 and len(serialized(page.records)) <= PAGE_BYTES
        assert page.truncated == bool(page.continuation)
        assert page.status in {"ok", "unavailable"}
        assert page.status != "ok" or page.records
        records.extend(page.records)
        if not page.continuation:
            return records
        token = page.continuation
    pytest.fail("pagination failed to terminate")


def test_all_sources_across_fresh_runs(bundle: Bundle) -> None:
    common = {"access_logs": 25, "backend_logs": 4, "configuration": 1, "http_exchanges": 5}
    counts = {
        RESTRICTED: common,
        FULL: {**common, "service_state": 10, "service_logs": 3},
        HEALTHY: {"access_logs": 7, "backend_logs": 4, "service_state": 2},
    }
    previous: set[str] = set()
    for cid in (RESTRICTED, FULL, RESTRICTED, HEALTHY):
        replay, trace = bundle.open_case(cid)
        assert trace.run_id not in previous and not trace.evidence and not trace.sections
        assert trace.inventory_digest == bundle.digest
        previous.add(trace.run_id)
        window = replay.case.incident_window
        path = Path(__file__).resolve().parents[1] / "datasets/public/cases" / cid / "manifest.yaml"
        manifest = yaml.safe_load(path.read_bytes())
        assert set(SOURCES) == {s["source_id"] for s in manifest["sources"]}
        for source in manifest["sources"]:
            sid = source["source_id"]
            page = replay.read(sid, window.start, window.end)
            assert page.status == ("ok" if sid in counts[cid] else "unavailable")
            assert page.coverage == source["coverage"]
            records = read_all(replay, sid)
            assert len(records) == counts[cid].get(sid, 0)
            expected = sorted(source["artifacts"], key=lambda a: (instant(a["observed_at"]), a["evidence_id"]))
            for record, artifact in zip(records, expected, strict=True):
                assert record["source_id"] == sid
                for key in ("observed_at", "evidence_id", "provenance"):
                    assert record[key] == artifact[key]
        assert len(trace.evidence) == sum(counts[cid].values())


def test_runtime_support_and_projection(bundle: Bundle) -> None:
    restricted, _ = bundle.open_case(RESTRICTED)
    full, _ = bundle.open_case(FULL)
    for sid in ("access_logs", "backend_logs", "http_exchanges", "configuration"):
        assert [{k: v for k, v in r.items() if k != "evidence_id"} for r in read_all(restricted, sid)] == [
            {k: v for k, v in r.items() if k != "evidence_id"} for r in read_all(full, sid)
        ]
    state = read_all(full, "service_state")
    assert {"stop", "start"} <= {r.get("action") for r in state}
    assert {"gaierror", "resolved"} <= {r.get("result") for r in state}
    exchanges = read_all(restricted, "http_exchanges")
    assert [r["status"] for r in exchanges] == [503, 503, 204, 204, 204]
    for r in exchanges:
        assert r["request_id"] is None and r["duration_us"] is None
        assert r["headers"].keys() <= HEADERS
        assert "body_text" not in r and r["body_capture"]
        if r["status"] == 503:
            assert r["headers"]["Retry-After"] == "60"
            assert r["body"]["error"]["code"] == "quota_unavailable"
            assert r["body"]["error"]["message"]
        else:
            assert r["body"] is None
    exchanges[0]["headers"].clear()
    assert read_all(restricted, "http_exchanges")[0]["headers"]["Retry-After"] == "60"


def test_refresh_and_configuration(bundle: Bundle) -> None:
    healthy, _ = bundle.open_case(HEALTHY)
    page = healthy.read("access_logs", "2026-12-26T19:45:33Z", "2026-12-26T19:45:35Z", path=ROUTE)
    assert [r["status"] for r in page.records] == [204] * 3
    assert all(r["provenance"] == "historical" for r in read_all(healthy, "backend_logs"))
    assert any(r["status"] == 503 and r["provenance"] == "historical" for r in read_all(healthy, "access_logs"))
    replay, _ = bundle.open_case(RESTRICTED)
    window = replay.case.incident_window
    (sample,) = read_all(replay, "configuration", keys=["redis_port"])
    assert sample["redis_port"] == 6379 and "redis_host" not in sample
    narrow = replay.read("configuration", window.start, sample["observed_at"])
    assert narrow.status == "no_matches" and narrow.coverage == "partial"
    assert replay.read("configuration", sample["observed_at"], window.end).records[0]["redis_port"] == 6379
    denied = replay.read("configuration", window.start, window.end, keys=["redis_port", "password"])
    assert denied.status == "denied" and not denied.records


def test_query_and_trace_scope(bundle: Bundle) -> None:
    full, trace = bundle.open_case(FULL)
    window = full.case.incident_window
    start, end = window.start, window.end
    page = full.read("access_logs", start, end)
    assert len(page.records) == 10 and page.continuation
    token = page.continuation
    assert full.read("access_logs", start, end, continuation=token, status=503).status == "denied"
    assert full.read("access_logs", start, end, continuation="").status == "invalid_request"
    assert full.read("access_logs", start, end, continuation=token, path=ROUTE).status == "denied"
    assert full.read("backend_logs", start, end, continuation=token).status == "denied"
    assert full.read("access_logs", "2026-12-26T19:30:00Z", end, continuation=token).status == "denied"
    assert full.read("access_logs", start, end, continuation=token + "x").status == "denied"
    for cid in (FULL, RESTRICTED):
        other, fresh = bundle.open_case(cid)
        assert other.read("access_logs", start, end, continuation=token).status == "denied"
        assert not fresh.evidence and not fresh.sections
        with pytest.raises(ValueError):
            fresh.validate(trace.run_id, FULL, {"ev-001"}, set())
    with pytest.raises(ValueError):
        bundle.open_case("../private/labels")
    assert full.read("access_logs", start, end, path="../../private").status == "denied"
    assert full.read("access_logs", start, end, case_id=RESTRICTED).status == "denied"
    assert full.read("access_logs", start, end, request_id=None).status == "invalid_request"
    assert full.read("access_logs", start, end, request_id="unknown").status == "no_matches"
    assert not any(word in json.dumps(page.model_dump()) for word in ("private/", "catalog_id", "variant_of"))
    with pytest.raises(ValueError):
        trace.validate(trace.run_id, FULL, {"ev-011"}, set())
    with pytest.raises(ValueError):
        trace.validate(trace.run_id, RESTRICTED, {"ev-001"}, set())
    for key in ("general-inbound-policy", "device-evidence-quota", "import-sessions-driven-by-a-device"):
        (citation,) = [c for c in bundle.corpus if c.endswith("#" + key)]
        with pytest.raises(ValueError):
            trace.validate(trace.run_id, FULL, set(), {citation})
        section = deliver(bundle.corpus, trace, citation)
        if key == "import-sessions-driven-by-a-device":
            assert ROUTE in section.text
        elif key == "device-evidence-quota":
            assert "quota_unavailable" in section.text
        else:
            assert "300" in section.text
        assert section.references and section.revision and section.digest and section.text.startswith("## ")
        trace.validate(trace.run_id, FULL, {"ev-001"}, {citation})
    with pytest.raises(ValueError):
        deliver(bundle.corpus, trace, "../docs/answers.md")
