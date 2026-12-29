"""Load the reviewed release before opening any replay session."""

import re
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from incident_agent.contracts import CONFIG_KEYS, Case, Manifest, instant
from incident_agent.replay import Capture, Record, Replay, Trace

from .inputs import SELECTOR, Inventory, Label, Selected, Selection, mapping, require
from .knowledge import Section, sections

HEADERS = {"Content-Type", "Content-Length", "Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining"}
COMMON = {"evidence_id", "source_id", "observed_at", "source"}
FIELDS = {
    "access_logs": {"method", "path", "protocol", "status", "request_id"},
    "backend_logs": {"excerpt", "request_id"},
    "service_logs": {"message"},
    "service_state": {
        "action",
        "command",
        "container",
        "containers",
        "detail",
        "errno",
        "exit_code",
        "host",
        "oom_killed",
        "operation",
        "output",
        "port",
        "result",
        "signal",
        "started_at",
        "status_at_inspection",
        "time_basis",
        "time_field",
    },
    "configuration": CONFIG_KEYS,
    "http_exchanges": {
        "scope",
        "time_basis",
        "inspection_finished_at",
        "method",
        "path",
        "status",
        "request_id",
        "duration_us",
        "headers",
        "body",
        "body_capture",
    },
}


def validate_fields(raw: Record) -> None:
    """Reject coercion and unexpected nested data before anything reaches a public view."""
    for key, value in raw.items():
        if key in {"request_id", "duration_us", "body", "body_text"} and value is None:
            continue
        if key in {"headers", "body"}:
            require(isinstance(value, dict), "invalid HTTP mapping")
        elif key == "containers":
            require(isinstance(value, list), "expected container samples")
            for sample in value:
                require(
                    isinstance(sample, dict) and sample.keys() == {"name", "status", "health", "started_at"},
                    "invalid container sample",
                )
                require(all(isinstance(v, str) for v in sample.values()), "invalid container fields")
                instant(sample["started_at"])
        elif key in {"port", "status", "signal", "exit_code", "errno", "duration_us", "redis_port"}:
            require(type(value) is int, "invalid integer")
        elif key.endswith(("_enabled", "_fail_open")) or key == "oom_killed":
            require(isinstance(value, bool), "invalid boolean")
        elif key.endswith("_timeout_seconds"):
            require(type(value) in (int, float) and 0 < value < float("inf"), "invalid timeout")
        else:
            require(isinstance(value, str), "invalid text field")
            if key in {"observed_at", "started_at", "inspection_finished_at"}:
                instant(value)


def project(raw: Record, provenance: str) -> Record:
    source = raw["source_id"]
    fields = COMMON | FIELDS[source]
    if source == "service_state":
        shapes = (
            {"action", "container"},
            {"action", "container", "signal"},
            {"action", "container", "exit_code"},
            {"container", "time_field", "started_at", "status_at_inspection", "exit_code", "oom_killed"},
            {"operation", "host", "port", "result"},
            {"operation", "host", "port", "result", "errno", "detail"},
            {"container", "command", "started_at", "result"},
            {"containers", "time_basis"},
            {"container", "started_at", "output", "exit_code"},
        )
        require(raw.keys() - COMMON in shapes, "unrecognized service observation")
    else:
        require(fields <= raw.keys(), "missing record fields")
    require(raw.keys() <= fields | ({"body_text"} if source == "http_exchanges" else set()), "unexpected record field")
    validate_fields(raw)
    record = {k: v for k, v in raw.items() if k in fields}
    record["provenance"] = provenance
    if source == "http_exchanges":
        require(all(v is None or isinstance(v, str) for v in raw["headers"].values()), "invalid response header")
        require((raw["status"] == 204) == (raw["body"] is None), "inconsistent capture")
        record["headers"] = {k: v for k, v in raw["headers"].items() if k in HEADERS}
        if raw["body"] is not None:
            error = raw["body"].get("error")
            require(isinstance(error, dict) and {"code", "message"} <= error.keys(), "invalid HTTP error")
            require(all(isinstance(error[k], str) for k in ("code", "message")), "invalid error payload")
            record["body"] = {"error": {"code": error["code"], "message": error["message"]}}
    return record


@dataclass
class View:
    case: Case
    sources: dict[str, Capture]
    label: Label
    originals: dict[str, Record]


def load_view(inventory: Inventory, selection: Selection, item: Selected) -> View:
    cid = item.case_id
    folder = f"{selection.case_root}/{cid}"
    case = Case.model_validate(inventory.metadata(f"{folder}/case.yaml"))
    manifest = Manifest.model_validate(inventory.metadata(f"{folder}/manifest.yaml"))
    label = Label.model_validate(inventory.metadata(f"{selection.label_root}/{cid}.yaml"))
    require(cid == case.case_id == manifest.case_id == label.case_id, "case mismatch")
    window = case.incident_window
    sources: dict[str, Capture] = {}
    originals: dict[str, Record] = {}
    for source in manifest.sources:
        records = []
        for artifact in sorted(source.artifacts, key=lambda a: (instant(a.observed_at), a.evidence_id)):
            eid = artifact.evidence_id
            require(eid not in originals and artifact.path == f"evidence/{eid}.json", "duplicate ID or invalid path")
            require(instant(window.start) <= instant(artifact.observed_at) < instant(window.end), "outside window")
            raw = mapping(inventory.take(f"{folder}/{artifact.path}"), is_json=True)
            require(raw["evidence_id"] == eid and raw["source_id"] == source.source_id, "evidence mismatch")
            require(raw["observed_at"] == artifact.observed_at, "timestamp mismatch")
            originals[eid] = raw
            records.append(project(raw, artifact.provenance))
        sources[source.source_id] = Capture(source.availability == "available", source.coverage, tuple(records))
    require(len(originals) == item.record_count, "wrong record count")
    label.validate_refs(set(originals))
    return View(case, sources, label, originals)


def expand(value: str) -> list[str]:
    match = re.fullmatch(r"ev-(\d{3})(?:\.\.ev-(\d{3}))?", value)
    if not match:
        raise ValueError("invalid lineage range")
    first, last = int(match[1]), int(match[2] or match[1])
    require(first <= last, "reversed range")
    return [f"ev-{number:03}" for number in range(first, last + 1)]


def compare_records(parent: View, child: View, old: str, new: str) -> None:
    require(old in parent.originals and new in child.originals, "missing lineage reference")
    require(parent.originals[old] | {"evidence_id": new} == child.originals[new], "inconsistent lineage")


def check_lineage(views: dict[str, View], lineage: Record, splits: Record) -> None:
    """All three reviewed cases belong to one development group, including historical donors."""
    (group,) = splits["groups"]
    captures = lineage["captures"]
    require(group["split"] == "development" and not splits["holdout"], "unexpected split")
    require(Counter(group["case_ids"]) == Counter(views.keys()), "invalid split membership")
    require(Counter(group["capture_ids"]) == Counter(c["capture_id"] for c in captures), "capture split mismatch")
    require(len(set(group["capture_ids"])) == len(captures), "duplicate capture")
    require(Counter(cid for c in captures for cid in c["case_ids"]) == Counter(views.keys()), "lineage membership")
    for capture in captures:
        for cid in capture["case_ids"]:
            label = views[cid].label
            require(label.capture_id == capture["capture_id"], "unrelated capture")
            require(label.reproduction.application_revision == capture["revision"], "wrong revision")
            if label.variant_of is None:
                require(label.catalog_id == capture["catalog_id"], "catalog mismatch")
        for variant in capture.get("variants", []):
            child = views[variant["case_id"]]
            parent = views[variant["variant_of"]]
            require(
                child.label.variant_of == parent.case.case_id and parent.label.variant_of is None, "invalid variant"
            )
            require(child.label.capture_id == parent.label.capture_id, "cross-capture variant")
            mapped: list[str] = []
            original: list[str] = []
            for pair in variant["evidence_id_map"]:
                old = expand(pair["parent"])
                original.extend(old)
                if pair["child"] is not None:
                    new = expand(pair["child"])
                    mapped.extend(new)
                    for a, b in zip(old, new, strict=True):
                        compare_records(parent, child, a, b)
            require(Counter(mapped) == Counter(child.originals.keys()), "incomplete child mapping")
            require(Counter(original) == Counter(parent.originals.keys()), "incomplete parent mapping")
        for donor in capture.get("historical_inputs", []):
            parent = views[donor["case_id"]]
            require(parent.label.capture_id == donor["capture_id"], "invalid donor")
            (recipient,) = capture["case_ids"]
            child = views[recipient]
            historical = [
                r["evidence_id"]
                for src in child.sources.values()
                for r in src.records
                if r["provenance"] == "historical"
            ]
            require(Counter(donor["evidence_id_map"].values()) == Counter(historical), "historical mismatch")
            for old_id, new_id in donor["evidence_id_map"].items():
                compare_records(parent, child, old_id, new_id)


@dataclass
class Bundle:
    digest: str
    views: dict[str, View]
    corpus: dict[str, Section]

    def open_case(self, case_id: str) -> tuple[Replay, Trace]:
        if case_id not in self.views:
            raise ValueError("unapproved case")
        view = self.views[case_id]
        trace = Trace(case_id, inventory_digest=self.digest)
        return Replay(view.case, deepcopy(view.sources), trace), trace


def load_bundle(root: Path) -> Bundle:
    """Fail closed before returning any case, including when another view is invalid."""
    inventory = Inventory(root / "datasets")
    selection = Selection.model_validate(inventory.metadata(SELECTOR))
    selection.check()
    inventory.take(selection.review)
    knowledge = inventory.metadata(selection.knowledge)
    splits = inventory.metadata(selection.splits)
    require(selection.milestone == knowledge["milestone"] == splits["milestone"], "milestone mismatch")
    views = {c.case_id: load_view(inventory, selection, c) for c in selection.cases}
    check_lineage(views, inventory.metadata(selection.lineage), splits)
    require(not inventory.pending, "extra inventory input")
    corpus = sections(root, knowledge)
    # Retain only projected sources after comparing raw cross-view lineage.
    for view in views.values():
        view.originals.clear()
    return Bundle(inventory.digest, views, corpus)
