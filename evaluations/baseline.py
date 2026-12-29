"""Freeze the exact B0 user input offline. Keep the fixture and trace on the evaluator side."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from incident_agent.contracts import instant
from incident_agent.replay import Record, Replay, Trace
from incident_agent.report import Report

from .inputs import mapping
from .replay import Bundle, load_bundle

ROUTE = "/api/v1/collection/import-sessions/active"
MAX_BYTES = 4096
VERSION = "b0-redis-v1"


def encode(data: object) -> bytes:
    """Canonical wire bytes. Whitespace, Unicode and key order affect the budget and digest."""
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _read(replay: Replay, source: Literal["access_logs", "backend_logs"]) -> list[Record]:
    window = replay.case.incident_window
    filters = {"path": ROUTE} if source == "access_logs" else {}
    rows: list[Record] = []
    token: str | None = None
    seen: set[str] = set()
    while True:
        page = replay.read(source, window.start, window.end, continuation=token, **filters)
        if page.status not in {"ok", "no_matches"} or page.truncated != bool(page.continuation):
            raise ValueError("incomplete baseline source")
        for row in page.records:
            eid = row["evidence_id"]
            if eid in seen:
                raise ValueError("duplicate baseline evidence")
            seen.add(eid)
            rows.append(row)
        if not page.continuation:
            break
        if not page.records:
            raise ValueError("baseline pagination stalled")
        token = page.continuation
    return sorted(rows, key=lambda r: (instant(r["observed_at"]), r["evidence_id"]))


def _sample(access: list[Record]) -> list[Record]:
    """Keep one example per boundary, even when the change coincides with the last request."""
    if not access:
        return []
    change = next((i for i, r in enumerate(access) if r["status"] != access[0]["status"]), None)
    indices = {0, len(access) - 1}
    if change is not None:
        indices.add(change)
    return [access[i] for i in sorted(indices)]


def _excerpt(value: str) -> str:
    """Project reviewed log shapes into safe, fixed text. Never pass arbitrary log strings through."""
    if value.startswith("File ") and value.endswith("in acquire"):
        return "Stack frame in rate limiter acquisition (location withheld)."
    if "WARNING" in value and value.endswith("Redis rate limiter unavailable; allowing request policy=default"):
        return "Warning: Redis rate limiter unavailable. Request allowed under default policy."
    if value.startswith("socket.gaierror:") and value.endswith("Name or service not known"):
        return "socket.gaierror: Name or service not known."
    if value.startswith("redis.exceptions.ConnectionError:") and value.endswith("Name or service not known."):
        return "Redis connection error: Name or service not known."
    return "[Unrecognized log excerpt withheld]"


def _public_record(record: Record) -> Record:
    item = {key: record[key] for key in ("evidence_id", "observed_at", "source_id", "provenance")}
    if record["source_id"] == "access_logs":
        item["status"] = record["status"]
        if record["method"] != "GET":
            raise ValueError("unreviewed route method")
        item["method"] = "GET"
    else:
        item["excerpt"] = _excerpt(record["excerpt"])
    return item


@dataclass(frozen=True)
class Fixture:
    """Only payload goes to inference. Keep identity, digest and citation scope local."""

    run_id: str
    case_id: str
    inventory_digest: str
    payload: bytes
    visible: frozenset[str]
    omitted: tuple[str, ...]

    @property
    def digest(self) -> str:
        return sha256(self.payload).hexdigest()

    def validate(self, trace: Trace, report: Report) -> None:
        """Limit citations to the frozen subset even if the reader fetched additional pages."""
        if trace.inventory_digest != self.inventory_digest:
            raise ValueError("inventory mismatch")
        cited = report.citations()
        trace.validate(self.run_id, self.case_id, cited, set())
        if not cited <= self.visible:
            raise ValueError("citation outside the fixed excerpt")

    def parse_report(self, trace: Trace, response: bytes) -> Report:
        """Check the provider's original JSON, including duplicate keys, before scoring."""
        report = Report.model_validate(mapping(response, is_json=True))
        self.validate(trace, report)
        return report


def _pack(replay: Replay, selected: list[Record], counts: dict[str, int]) -> tuple[bytes, frozenset[str]]:
    case = replay.case
    context: dict[str, Any] = {
        "version": VERSION,
        "reported_symptom": case.reported_symptom,
        "incident_window": case.incident_window.model_dump(),
        "correlation": case.correlation.model_dump(),
        "route": ROUTE,
    }
    records = [_public_record(row) for row in selected]
    while True:
        omitted = counts.copy()
        for item in records:
            omitted[item["source_id"]] -= 1
        payload = encode({**context, "records": records, "omitted": omitted})
        if len(payload) <= MAX_BYTES:
            return payload, frozenset(item["evidence_id"] for item in records)
        if not records:
            raise ValueError("public case exceeds the baseline byte budget")
        records.pop()


def freeze(bundle: Bundle, case_id: str) -> tuple[Fixture, Trace]:
    """Build the baseline in a fresh session with no service, retrieval or private label reads."""
    replay, read_trace = bundle.open_case(case_id)
    access = _read(replay, "access_logs")
    backend = _read(replay, "backend_logs")
    if not access:
        raise ValueError("review the frozen route before using this dataset")
    counts = {"access_logs": len(access), "backend_logs": len(backend)}
    payload, visible = _pack(replay, _sample(access) + backend[:4], counts)
    read_trace.validate(read_trace.run_id, case_id, set(visible), set())
    # Reading a page for sampling does not authorize the model to cite the entire page.
    trace = Trace(case_id, inventory_digest=bundle.digest, payload_digest=sha256(payload).hexdigest())
    trace.evidence.update(visible)
    omitted = tuple(row["evidence_id"] for row in access + backend if row["evidence_id"] not in visible)
    return Fixture(trace.run_id, trace.case_id, bundle.digest, payload, visible, omitted), trace


def export(root: Path) -> None:
    """Publish one complete fixture set. Require a version change for changed bytes."""
    bundle = load_bundle(root)
    fixtures = [freeze(bundle, cid)[0] for cid in bundle.views]
    runs = root / "runs"
    if runs.is_symlink():
        raise ValueError("unexpected output symlink")
    runs.mkdir(exist_ok=True)
    directory = runs / VERSION
    with TemporaryDirectory(dir=runs) as stage:
        for fixture in fixtures:
            folder = Path(stage) / fixture.case_id
            folder.mkdir()
            (folder / "excerpt.json").write_bytes(fixture.payload)
            metadata = {
                "inventory_digest": fixture.inventory_digest,
                "sha256": fixture.digest,
                "bytes": len(fixture.payload),
                "visible": sorted(fixture.visible),
                "omitted": fixture.omitted,
            }
            (folder / "ledger.json").write_bytes(encode(metadata))
        if directory.is_symlink():
            raise ValueError("unexpected output symlink")
        if directory.exists():
            for path in Path(stage).glob("*/*.json"):
                old = directory / path.relative_to(stage)
                if (
                    old.parent.is_symlink()
                    or old.is_symlink()
                    or not old.is_file()
                    or old.read_bytes() != path.read_bytes()
                ):
                    raise ValueError("fixture changed; review inputs and bump the baseline version")
            return
        Path(stage).rename(directory)


if __name__ == "__main__":
    export(Path.cwd())
