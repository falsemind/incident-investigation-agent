"""Evaluator-owned orchestration and scoring. No scoring inputs enter provider requests."""

import subprocess
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Any

from incident_agent.inference import INSTRUCTIONS, PROMPT_VERSION, REPAIR, Fake, Provider, fingerprint, schema_json
from incident_agent.luna import hosted
from incident_agent.report import Report

from .baseline import VERSION, encode, freeze
from .inputs import Label
from .investigate import INPUT_RATE, OUTPUT_RATE, SECONDS, Budget, Outcome, investigate
from .replay import Bundle, load_bundle


def score(report: Report | None, label: Label, error: str | None, visible: frozenset[str]) -> dict[str, Any]:
    """Measure exact status agreement. Leave semantic support for human review."""
    result: dict[str, Any] = {
        "valid_report": report is not None,
        "citations_valid": True if report else False if error == "invalid_citation" else None,
        "claim_support": None,
        "causal_precision": None,
        "causal_recall": None,
        "review": "pending" if report else "no_report",
        "operation_match": None,
        "full_case_diagnosis_match": None,
        "required_factors_without_visible_refs": None,
        "abstained": None,
        "false_positive": None,
    }
    if report:
        target = label.expected_assessment
        result.update(
            operation_match=report.operation_status == target.operation_status,
            full_case_diagnosis_match=report.diagnosis_status == target.diagnosis_status,
            required_factors_without_visible_refs=sum(
                visible.isdisjoint(factor.evidence_ids) for factor in target.required_supported_factors
            ),
            abstained=report.operation_status == "unknown",
            false_positive=report.operation_status == "failed" if target.operation_status == "healthy" else None,
        )
    return result


def revision(root: Path) -> dict[str, str | None]:
    """Fingerprint the actual code too, since a development checkout may contain uncommitted work."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, check=True, text=True, timeout=3
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    digest = sha256()
    for folder in ("evaluations", "src/incident_agent"):
        for path in sorted((root / folder).glob("*.py")):
            digest.update(path.relative_to(root).as_posix().encode() + b"\0" + sha256(path.read_bytes()).digest())
    return {"commit": commit, "code_sha256": digest.hexdigest()}


async def run_case(
    bundle: Bundle, cid: str, provider: Provider, budget: Budget, runs: Path, code: dict[str, str | None]
) -> Outcome:
    """A fresh run directory and trace isolate each investigation, including failures."""
    fixture, trace = freeze(bundle, cid)
    folder = runs / fixture.run_id
    folder.mkdir(mode=0o700)
    ledger = {
        "run_id": fixture.run_id,
        "case_id": cid,
        "inventory_digest": fixture.inventory_digest,
        "payload_sha256": fixture.digest,
        "bytes": len(fixture.payload),
        "visible": sorted(fixture.visible),
        "omitted": fixture.omitted,
    }
    settings = {
        **code,
        "config": "b0",
        "split": "development",
        "provider": provider.name,
        "model": provider.model,
        "benchmark_eligible": provider.name == "openai",
        "baseline": VERSION,
        "prompt": PROMPT_VERSION,
        "prompt_sha256": fingerprint(INSTRUCTIONS),
        "repair_sha256": fingerprint(INSTRUCTIONS + REPAIR),
        "schema_sha256": fingerprint(schema_json()),
        "retrieval": False,
        "tool_limit": 0,
        "seconds": SECONDS,
        "max_calls": 2,
        "remaining_at_start": asdict(budget),
        "rates_nanos": {"input": INPUT_RATE, "output": OUTPUT_RATE} if provider.name == "openai" else None,
    }
    (folder / "config.json").write_bytes(encode(settings))
    (folder / "ledger.json").write_bytes(encode(ledger))
    events: list[dict[str, Any]] = []
    started = monotonic()
    with (folder / "events.jsonl").open("xb") as stream:

        def emit(event: dict[str, Any]) -> None:
            events.append(event)
            stream.write(encode(event) + b"\n")
            stream.flush()

        emit({"event": "input", "digest": fixture.digest, "visible": sorted(fixture.visible), "tool_reads": 0})
        outcome = await investigate(fixture, trace, provider, budget, emit)
        report = outcome.report
        emit(
            {
                "event": "stop",
                "reason": report.stop_reason if report else outcome.error,
                "elapsed_ms": round((monotonic() - started) * 1000),
            }
        )
    if report:
        (folder / "report.json").write_bytes(encode(report.model_dump(mode="json")))
    # Private evaluation begins only after the provider loop has stopped.
    private = folder / "private"
    private.mkdir(mode=0o700)
    metrics = score(report, bundle.views[cid].label, outcome.error, fixture.visible)
    attempts = [event for event in events if event["event"] == "attempt"]
    totals = {
        k: sum(e[k] for e in attempts) if all(e[k] is not None for e in attempts) else None
        for k in ("input_tokens", "output_tokens", "cost_nanos")
    }
    metrics.update(**totals, attempts=len(attempts), error=outcome.error, comparable=settings["benchmark_eligible"])
    (private / "score.json").write_bytes(encode(metrics))
    print(f"{cid} {provider.name} {outcome.error or 'valid'} calls={len(attempts)} run={fixture.run_id}")
    return outcome


async def execute(root: Path, case: str | None, name: str, budget: Budget) -> int:
    """Verify the entire reviewed release before considering any hosted call."""
    bundle = load_bundle(root)
    if case is not None and case not in bundle.views:
        raise ValueError("case outside approved development split")
    selected = [case] if case is not None else sorted(bundle.views)
    if name not in {"fake", "openai"}:
        raise ValueError("unknown provider")
    runs = root / "runs"
    if runs.is_symlink():
        raise ValueError("invalid runs directory")
    runs.mkdir(exist_ok=True, mode=0o700)
    code = revision(root)

    async def run(provider: Provider) -> int:
        failures = 0
        for cid in selected:
            result = await run_case(bundle, cid, provider, budget, runs, code)
            failures += int(result.error is not None)
        return int(failures > 0)

    if name == "fake":
        return await run(Fake())
    async with hosted() as adapter:
        return await run(adapter)
