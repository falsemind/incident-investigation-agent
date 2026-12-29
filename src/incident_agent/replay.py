"""Read-only replay. The evaluator supplies a single validated, projected case."""

import json
import secrets
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import Field, ValidationError

from .contracts import CONFIG_KEYS, Case, Contract, Source, instant

Record = dict[str, Any]
PAGE_BYTES = 8192
PAGE_COUNT = 10
Status = Literal["ok", "no_matches", "unavailable", "invalid_request", "denied", "error"]


@dataclass(frozen=True)
class Capture:
    available: bool
    coverage: str
    records: tuple[Record, ...]


class Query(Contract):
    source_id: Source
    start: str
    end: str
    keys: tuple[str, ...] | None = None
    path: str | None = None
    method: str | None = None
    status: int | None = Field(default=None, ge=100, le=599)
    request_id: str | None = Field(default=None, min_length=1)
    continuation: str | None = Field(default=None, min_length=1, max_length=128)


class Page(Contract):
    status: Status
    records: list[Record] = Field(default_factory=list)
    coverage: str = "unknown"
    truncated: bool = False
    continuation: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


@dataclass
class Trace:
    """The evaluator keeps the original sets. Only returned content is citable."""

    case_id: str
    inventory_digest: str = ""
    payload_digest: str | None = None
    run_id: str = field(default_factory=lambda: secrets.token_hex(16), init=False)
    evidence: set[str] = field(default_factory=set, init=False)
    sections: set[str] = field(default_factory=set, init=False)

    def validate(self, run_id: str, case_id: str, evidence: set[str], sections: set[str]) -> None:
        if (run_id, case_id) != (self.run_id, self.case_id):
            raise ValueError("citation scope mismatch")
        if not evidence <= self.evidence or not sections <= self.sections:
            raise ValueError("citation was not returned")


def serialized(records: list[Record]) -> bytes:
    return json.dumps(records, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _project(record: Record, query: Query) -> Record:
    if query.keys is None:
        return deepcopy(record)
    return {k: v for k, v in record.items() if k not in CONFIG_KEYS or k in query.keys}


def _matches(record: Record, query: Query) -> bool:
    return all(
        record.get(key) == getattr(query, key)
        for key in ("path", "method", "status", "request_id")
        if key in query.model_fields_set
    )


class Replay:
    def __init__(self, case: Case, captures: dict[str, Capture], trace: Trace) -> None:
        if trace.case_id != case.case_id or trace.evidence or trace.sections:
            raise ValueError("expected fresh matching trace")
        self.case = case
        self._captures = captures
        self._trace = trace
        self._cursors: dict[str, tuple[Query, int]] = {}

    def read(self, source_id: str, start: str, end: str, **options: Any) -> Page:
        """Accept tool fields only. Case, run and filesystem paths are never selectable."""
        if set(options) - {"path", "method", "status", "request_id", "keys", "continuation"}:
            return Page(status="denied", error="unsupported argument")
        if "keys" in options and isinstance(options["keys"], list):
            options["keys"] = tuple(options["keys"])
        try:
            query = Query.model_validate({"source_id": source_id, "start": start, "end": end, **options})
            window = self.case.incident_window
            if not instant(window.start) <= instant(start) < instant(end) <= instant(window.end):
                raise ValueError
        except (ValidationError, ValueError, TypeError):
            return Page(status="invalid_request", error="invalid source, filter or interval")

        if "keys" in options and (
            source_id != "configuration" or not query.keys or not CONFIG_KEYS.issuperset(query.keys)
        ):
            return Page(status="denied", error="invalid configuration selection")
        filters = {"path", "method", "status", "request_id"} & options.keys()
        allowed = {
            "access_logs": {"path", "method", "status", "request_id"},
            "http_exchanges": {"path", "method", "status", "request_id"},
            "backend_logs": {"request_id"},
        }
        if filters - allowed.get(source_id, set()) or any(options[k] is None for k in filters):
            return Page(status="invalid_request", error="unsupported or null filter")
        if query.path is not None and (
            not query.path.startswith("/") or ".." in query.path.split("/") or "%" in query.path or "\\" in query.path
        ):
            return Page(status="denied", error="invalid route")

        offset = 0
        base = query.model_copy(update={"continuation": None})
        if query.continuation is not None:
            cursor = self._cursors.get(query.continuation)
            if not cursor or cursor[0] != base:
                return Page(status="denied", error="invalid continuation")
            offset = cursor[1]

        source = self._captures[source_id]
        if not source.available:
            return Page(status="unavailable", coverage=source.coverage)
        lower, upper = instant(start), instant(end)
        matches = [
            record
            for record in source.records
            if lower <= instant(record["observed_at"]) < upper and _matches(record, query)
        ]
        if not matches:
            return Page(status="no_matches", coverage=source.coverage)

        records: list[Record] = []
        for record in matches[offset : offset + PAGE_COUNT]:
            item = _project(record, query)
            if len(serialized([*records, item])) > PAGE_BYTES:
                if not records:
                    return Page(status="error", coverage=source.coverage, error="record_too_large")
                break
            records.append(item)
        next_offset = offset + len(records)
        token = None
        if next_offset < len(matches):
            token = secrets.token_urlsafe(24)
            self._cursors[token] = (base, next_offset)
        self._trace.evidence.update(r["evidence_id"] for r in records)
        return Page(
            status="ok", records=records, coverage=source.coverage, truncated=token is not None, continuation=token
        )
