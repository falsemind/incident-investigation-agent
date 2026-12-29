"""B0 runner integration tests. All output is confined to disposable test directories."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from evaluations import experiment, runner
from evaluations.baseline import freeze
from evaluations.experiment import execute, run_case
from evaluations.investigate import Budget
from evaluations.replay import Bundle
from incident_agent.inference import Fake, Reply, Request, Usage
from incident_agent.luna import Luna
from incident_agent.report import Report

CASE = "case_0002"


def options(monkeypatch: pytest.MonkeyPatch, *flags: str) -> None:
    monkeypatch.setattr(sys, "argv", ["runner", "--split", "development", "--config", "b0", *flags])


@pytest.mark.parametrize(
    "flags",
    [
        ["--provider", "openai", "--case", CASE],
        ["--provider", "openai", "--case", CASE, "--max-tokens", "30000", "--max-usd", "1"],
        ["--provider", "openai", "--case", CASE, "--approve-hosted", "--max-usd", "0.01"],
        ["--provider", "fake", "--case", CASE, "--all"],
        ["--provider", "other", "--case", CASE],
        ["--provider", "fake", "--all", "--max-usd", "NaN"],
    ],
)
def test_cli_approval_gate(monkeypatch: pytest.MonkeyPatch, flags: list[str]) -> None:
    options(monkeypatch, *flags)
    with pytest.raises(SystemExit) as exc:
        runner.main()
    assert exc.value.code == 2


def test_scripted_runner(bundle: Bundle, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(experiment, "load_bundle", lambda base: bundle)
    monkeypatch.setattr(experiment, "hosted", lambda: pytest.fail("no hosted construction in fake mode"))
    options(monkeypatch, "--case", CASE, "--provider", "fake")
    assert runner.main() == 0
    (first,) = (tmp_path / "runs").iterdir()
    assert first.name == json.loads((first / "ledger.json").read_bytes())["run_id"]
    assert (first / "report.json").exists()
    options(monkeypatch, "--all", "--provider", "fake")
    assert runner.main() == 0
    folders = list((tmp_path / "runs").iterdir())
    assert len(folders) == 4
    for folder in folders:
        config = json.loads((folder / "config.json").read_bytes())
        ledger = json.loads((folder / "ledger.json").read_bytes())
        report = Report.model_validate_json((folder / "report.json").read_bytes())
        metrics = json.loads((folder / "private/score.json").read_bytes())
        events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
        assert [e["event"] for e in events] == ["input", "attempt", "stop"]
        assert config["provider"] == "fake" and config["config"] == "b0"
        assert config["retrieval"] is False and config["tool_limit"] == 0
        assert config["code_sha256"] and config["prompt_sha256"] and config["schema_sha256"]
        assert report.citations() <= set(ledger["visible"])
        fixture, _ = freeze(bundle, ledger["case_id"])
        assert ledger["payload_sha256"] == fixture.digest
        assert set(ledger["omitted"]) == set(fixture.omitted)
        assert metrics["valid_report"] and metrics["citations_valid"]
        assert metrics["attempts"] == 1 and metrics["cost_nanos"] == 0 and not metrics["comparable"]
        assert metrics["claim_support"] is None and metrics["review"] == "pending"
        assert "expected_assessment" not in json.dumps([config, ledger, events, metrics])


def test_attempt_failure_record(bundle: Bundle, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    private = b"should never reach the retry, logs or diagnostics"
    fixture, _ = freeze(bundle, CASE)

    def broken(request: Request) -> Reply:
        assert request.payload == fixture.payload
        assert private not in request.payload and private.decode() not in request.instructions
        return Reply("fake", Usage(0, 0), body=private)

    outcome = asyncio.run(run_case(bundle, CASE, Fake(broken), Budget(0, 0, 1024), tmp_path, {"commit": "test"}))
    assert outcome.error == "invalid_schema"
    (folder,) = tmp_path.iterdir()
    assert not (folder / "report.json").exists()
    score = json.loads((folder / "private/score.json").read_bytes())
    assert score["attempts"] == 2 and score["operation_match"] is None and score["full_case_diagnosis_match"] is None
    assert all(private not in f.read_bytes() for f in folder.rglob("*") if f.is_file())
    assert private.decode() not in capsys.readouterr().out


def test_invalid_case_never_reaches_inference(bundle: Bundle, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(experiment, "load_bundle", lambda root: bundle)
    monkeypatch.setattr(experiment, "hosted", lambda: pytest.fail("must block before constructing any provider"))
    with pytest.raises(ValueError):
        asyncio.run(execute(tmp_path, "../private/labels", "openai", Budget(50000, 10000000, 1024)))
    assert not (tmp_path / "runs").exists()


def test_missing_key_persists_an_unscored_attempt(bundle: Bundle, tmp_path: Path) -> None:
    outcome = asyncio.run(run_case(bundle, CASE, Luna(None), Budget(50000, 10000000, 1024), tmp_path, {}))
    assert outcome.error == "missing_credentials"
    (folder,) = tmp_path.iterdir()
    metrics: dict[str, Any] = json.loads((folder / "private/score.json").read_bytes())
    assert metrics["cost_nanos"] is None and metrics["claim_support"] is None
    assert not metrics["valid_report"] and metrics["abstained"] is None


def test_evaluator_metrics_are_separate_from_provider_input(bundle: Bundle) -> None:
    label = bundle.views[CASE].label
    data = asyncio.run(Fake().generate(Request(freeze(bundle, CASE)[0].payload, 1, 512))).body
    assert data is not None
    report = Report.model_validate_json(data)
    scored = experiment.score(report, label, None, freeze(bundle, CASE)[0].visible)
    assert scored["required_factors_without_visible_refs"] >= 1
    assert scored["abstained"] and scored["operation_match"] is False
    assert scored["full_case_diagnosis_match"] is False and scored["claim_support"] is None
