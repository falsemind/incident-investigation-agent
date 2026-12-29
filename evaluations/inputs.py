"""Evaluator-only byte and schema checks for the reviewed development inputs."""

import json
import re
from collections.abc import Hashable, Iterable
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from incident_agent.contracts import SOURCES, Contract

# Reviewed in docs/08-milestone-1-readiness-review.md. Never take a pin from the supplied bundle.
APPROVED = "1e65146b41d209a09efc583c4e9a3bac3b118b3fe6744659d4854e719abc83fa"
SELECTOR = "private/milestone-1.yaml"
INVENTORY = "private/SHA256SUMS"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def unique(pairs: Iterable[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        require(isinstance(key, str) and key not in result, "duplicate or invalid key")
        result[key] = value
    return result


class StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        return {key: value for key, value in unique(self.construct_pairs(node, deep=deep)).items()}


def mapping(data: bytes, *, is_json: bool = False) -> dict[str, Any]:
    value = json.loads(data, object_pairs_hook=unique) if is_json else yaml.load(data, Loader=StrictLoader)
    if not isinstance(value, dict):
        raise ValueError("expected a mapping")
    return value


def verified(root: Path, name: str, digest: str) -> bytes:
    parts = name.split("/")
    require(all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", part) for part in parts), "unsafe path")
    path = root
    for part in parts:
        path = path / part
        require(not path.is_symlink(), "symlink in input path")
    require(path.is_file() and path.resolve().is_relative_to(root.resolve()), "missing or external input")
    data = path.read_bytes()
    require(sha256(data).hexdigest() == digest, "unreviewed input")
    return data


class Inventory:
    """Read each entry once. Only serve the bytes checked against the approved inventory."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.digest = APPROVED
        require(not root.is_symlink(), "symlinked dataset")
        raw = verified(root, INVENTORY, self.digest)
        self.pending: dict[str, str] = {}
        for line in raw.decode().splitlines():
            digest, separator, path = line.partition("  ")
            require(bool(separator and re.fullmatch("[a-f0-9]{64}", digest)), "invalid checksum")
            require(path not in self.pending and path != INVENTORY, "duplicate inventory path")
            self.pending[path] = digest

    def take(self, name: str) -> bytes:
        if name not in self.pending:
            raise ValueError("unlisted or repeated input")
        return verified(self.root, name, self.pending.pop(name))

    def metadata(self, name: str) -> dict[str, Any]:
        data = mapping(self.take(name))
        require(data["schema_version"] == "0.1", "unknown schema")
        return data


class Selected(Contract):
    case_id: str = Field(pattern=r"^case_[0-9]{4}$")
    record_count: int = Field(gt=0)


class Selection(Contract):
    schema_version: Literal["0.1"]
    milestone: Literal["redis-m1"]
    inventory: Literal["private/SHA256SUMS"]
    knowledge: Literal["private/knowledge-manifest.yaml"]
    lineage: Literal["private/lineage.yaml"]
    splits: Literal["private/splits.yaml"]
    review: Literal["private/redis-milestone-1.md"]
    case_root: Literal["public/cases"]
    label_root: Literal["private/labels"]
    required_status: Literal["verified"]
    source_ids: list[str]
    cases: list[Selected]

    def check(self) -> None:
        require(set(self.source_ids) == SOURCES and len(self.source_ids) == len(SOURCES), "source mismatch")
        require(len(self.cases) == len({c.case_id for c in self.cases}) == 3, "invalid case membership")


class Verification(Contract):
    reviewed: Literal[True]
    notes: list[str]


class Reproduction(Contract):
    method: str
    steps: list[str]
    restore: list[str]
    application_revision: str
    injected_conditions: list[str]


class Claim(Contract):
    label: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    description: str | None = None


class Assessment(Contract):
    operation_status: str
    diagnosis_status: str
    observable_facts: list[Claim]
    required_supported_factors: list[Claim]
    optional_supported_factors: list[Claim]
    observed_impacts: list[Claim]
    unsupported_claims: list[str]
    relevant_missing_evidence: list[str]
    acceptable_next_steps: list[str]


class Label(Contract):
    schema_version: Literal["0.1"]
    case_id: str
    catalog_id: str
    capture_id: str
    variant_of: str | None
    status: Literal["verified"]
    reproduction: Reproduction
    expected_assessment: Assessment
    verification: Verification

    def validate_refs(self, ids: set[str]) -> None:
        assessment = self.expected_assessment
        for claims in (
            assessment.observable_facts,
            assessment.required_supported_factors,
            assessment.optional_supported_factors,
            assessment.observed_impacts,
        ):
            for claim in claims:
                require(set(claim.evidence_ids) <= ids, "nonlocal evidence")
