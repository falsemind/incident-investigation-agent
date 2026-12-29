"""One bounded B0 investigation, including schema repair and scoped citation checks."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Any

from incident_agent.inference import Failure, Provider, Reply, Request, Usage, schema_json
from incident_agent.replay import Trace
from incident_agent.report import Report

from .baseline import Fixture
from .inputs import mapping

# Uncached standard short-context Luna rates from docs/09, in billionths of a dollar per token.
INPUT_RATE = 100
OUTPUT_RATE = 500
SECONDS = 180


@dataclass
class Budget:
    """One shared command allowance. Stop spending after an unmetered hosted outcome."""

    tokens: int
    nanos: int
    output_limit: int
    blocked: bool = False

    def authorize(self, request: Request) -> Failure | None:
        """Reserve conservatively for UTF-8 input, schema, framing and the entire output."""
        if self.blocked:
            return "spend_limit"
        inputs = len(request.payload) + len(request.instructions.encode()) + len(schema_json().encode()) + 1024
        if inputs + request.output_limit > self.tokens:
            return "token_limit"
        if inputs * INPUT_RATE + request.output_limit * OUTPUT_RATE > self.nanos:
            return "spend_limit"
        return None

    def charge(self, usage: Usage | None) -> int | None:
        if usage is None:
            self.blocked = True
            return None
        cost = usage.input_tokens * INPUT_RATE + usage.output_tokens * OUTPUT_RATE
        self.tokens -= usage.tokens
        self.nanos -= cost
        return cost


@dataclass(frozen=True)
class Outcome:
    report: Report | None
    error: Failure | None


def _validate(fixture: Fixture, trace: Trace, response: bytes) -> Outcome:
    try:
        report = Report.model_validate(mapping(response, is_json=True))
    except (ValueError, RecursionError):
        return Outcome(None, "invalid_schema")
    try:
        fixture.validate(trace, report)
    except ValueError:
        return Outcome(None, "invalid_citation")
    return Outcome(report, None)


async def investigate(
    fixture: Fixture,
    trace: Trace,
    provider: Provider,
    budget: Budget,
    event: Callable[[dict[str, Any]], None],
) -> Outcome:
    """Run exactly one report request plus at most one fresh schema correction."""
    trace.validate(fixture.run_id, fixture.case_id, set(fixture.visible), set())
    if (
        trace.payload_digest != fixture.digest
        or trace.inventory_digest != fixture.inventory_digest
        or trace.sections
        or trace.evidence != fixture.visible
    ):
        raise ValueError("unexpected evidence scope")
    deadline = monotonic() + SECONDS
    for attempt in (1, 2):
        request = Request(fixture.payload, deadline, budget.output_limit, repair=attempt == 2)
        started = monotonic()
        denied = budget.authorize(request) if provider.name == "openai" else None
        if denied:
            event({"event": "blocked", "reason": denied, "attempt": attempt})
            return Outcome(None, denied)
        try:
            async with asyncio.timeout(max(0, deadline - started)):
                reply = await provider.generate(request)
        except TimeoutError:
            reply = Reply(provider.model, None, error="timeout")
        elapsed = monotonic() - started
        usage = reply.usage
        cost = budget.charge(usage) if provider.name == "openai" else 0
        if started + elapsed >= deadline:
            outcome = Outcome(None, "timeout")
        elif budget.tokens < 0 or (usage is not None and usage.output_tokens > request.output_limit):
            outcome = Outcome(None, "token_limit")
        elif budget.nanos < 0:
            outcome = Outcome(None, "spend_limit")
        elif reply.error:
            outcome = Outcome(None, reply.error)
        elif reply.body is not None:
            outcome = _validate(fixture, trace, reply.body)
        else:
            raise ValueError("missing inference outcome")
        event(
            {
                "event": "attempt",
                "attempt": attempt,
                "model": reply.model,
                "elapsed_ms": round(elapsed * 1000),
                "input_tokens": usage.input_tokens if usage else None,
                "output_tokens": usage.output_tokens if usage else None,
                "cost_nanos": cost,
                "error": outcome.error,
            }
        )
        if attempt == 1 and outcome.error == "invalid_schema":
            continue
        return outcome
    raise AssertionError("unreachable")
