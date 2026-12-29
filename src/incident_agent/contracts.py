"""Contracts for the reviewed Redis replay format."""

import re
from datetime import datetime
from typing import Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Source = Literal["access_logs", "backend_logs", "service_logs", "service_state", "http_exchanges", "configuration"]
SOURCES = frozenset(get_args(Source))
CONFIG_KEYS = frozenset(
    {
        "inbound_rate_limit_enabled",
        "inbound_rate_limit_backend",
        "general_limiter_fail_open",
        "device_evidence_limiter_fail_open",
        "inbound_rate_limit_redis_timeout_seconds",
        "redis_host",
        "redis_port",
    }
)


def instant(value: str) -> tuple[datetime, int]:
    """Order UTC instants without rounding fractional seconds to microseconds."""
    match = re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z", value)
    if not match:
        raise ValueError("expected a UTC timestamp")
    return datetime.fromisoformat(match[1] + "+00:00"), int((match[2] or "").ljust(9, "0"))


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Window(Contract):
    start: str
    end: str
    timezone: Literal["UTC"]

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if instant(self.start) >= instant(self.end):
            raise ValueError("empty incident window")
        return self


class Correlation(Contract):
    request_id: str | None
    job_id: str | None


class Case(Contract):
    schema_version: Literal["0.1"]
    case_id: str = Field(pattern=r"^case_[0-9]{4}$")
    reported_symptom: str = Field(min_length=1)
    incident_window: Window
    correlation: Correlation


class Artifact(Contract):
    evidence_id: str = Field(pattern=r"^ev-[0-9]{3}$")
    path: str
    format: Literal["json"]
    provenance: Literal["captured", "historical"]
    observed_at: str


class Declaration(Contract):
    source_id: Source
    availability: Literal["available", "unavailable"]
    coverage: Literal["partial", "complete", "unknown"]
    artifacts: list[Artifact]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.availability == "unavailable" and self.artifacts:
            raise ValueError("unavailable source has evidence")
        return self


class Manifest(Contract):
    schema_version: Literal["0.1"]
    case_id: str
    sources: list[Declaration]

    @model_validator(mode="after")
    def complete(self) -> Self:
        if len(self.sources) != len(SOURCES) or {s.source_id for s in self.sources} != SOURCES:
            raise ValueError("invalid source declarations")
        return self
