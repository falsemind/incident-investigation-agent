"""Fault injection is isolated to temporary evaluator copies."""

import shutil
from hashlib import sha256
from pathlib import Path

import pytest
import yaml

from evaluations import inputs
from evaluations.inputs import INVENTORY, mapping, verified
from evaluations.knowledge import sections
from evaluations.replay import Bundle, load_bundle, project

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("raw", [b"a: one\na: two", b"outer:\n  a: 1\n  a: 2", b"1: nonstring"])
def test_yaml_duplicate_or_invalid_keys(raw: bytes) -> None:
    with pytest.raises(ValueError):
        mapping(raw)


def test_duplicate_json() -> None:
    with pytest.raises(ValueError):
        mapping(b'{"a":{"id":1,"id":2}}', is_json=True)


def test_reject_unexpected_fields_and_malformed_records() -> None:
    sample = {
        "source_id": "backend_logs",
        "evidence_id": "ev-001",
        "source": "backend",
        "observed_at": "2026-12-26T19:30:00Z",
        "request_id": None,
        "excerpt": "sample",
    }
    assert project(sample, "captured")["request_id"] is None
    for change in ({"excerpt": {"private": "answer"}}, {"diagnosis": "answer"}, {"observed_at": "invalid"}):
        with pytest.raises(ValueError):
            project(sample | change, "captured")


def test_bad_inventory_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / INVENTORY
    path.parent.mkdir()
    line = "0" * 64 + "  public/cases/case_0002/case.yaml\n"
    path.write_text(line * 2)
    monkeypatch.setattr(inputs, "APPROVED", sha256(path.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="duplicate"):
        inputs.Inventory(tmp_path)


def test_inventory_path_policy(tmp_path: Path) -> None:
    target = tmp_path / "data"
    target.write_bytes(b"record")
    digest = sha256(target.read_bytes()).hexdigest()
    assert verified(tmp_path, "data", digest) == b"record"
    (tmp_path / "alias").symlink_to(target)
    (tmp_path / "folder").symlink_to(tmp_path, target_is_directory=True)
    for path in ("alias", "folder/data", "../data", "./data", "a//data", str(target), "missing", "data/../data"):
        with pytest.raises(ValueError):
            verified(tmp_path, path, digest)


@pytest.fixture
def release(tmp_path: Path, bundle: Bundle) -> Path:
    """Copy exactly the checked inputs. Never copy unrelated working files or credentials."""
    inventory = ROOT / "datasets" / INVENTORY
    paths = [Path("datasets") / INVENTORY]
    paths.extend(Path("datasets") / line.split("  ")[1] for line in inventory.read_text().splitlines())
    paths.extend(
        Path(doc["path"])
        for doc in yaml.safe_load((ROOT / "datasets/private/knowledge-manifest.yaml").read_bytes())["documents"]
    )
    for path in paths:
        (tmp_path / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / path, tmp_path / path)
    return tmp_path


def test_untrusted_bytes(release: Path) -> None:
    for path in (
        "datasets/private/SHA256SUMS",
        "datasets/public/cases/case_0002/evidence/ev-001.json",
        "knowledge_base/vinyl_listen/redis.md",
    ):
        file = release / path
        original = file.read_bytes()
        file.write_bytes(original + b"\n")
        with pytest.raises(ValueError):
            load_bundle(release)
        file.write_bytes(original)
    (release / "datasets/public/cases/case_0003/case.yaml").unlink()
    with pytest.raises(ValueError):
        load_bundle(release)


@pytest.mark.parametrize(
    ("name", "before", "after"),
    [
        ("private/labels/case_0002.yaml", "status: verified", "status: draft"),
        ("private/labels/case_0003.yaml", "reviewed: true", "reviewed: false"),
        ("private/labels/case_0002.yaml", "ev-003", "ev-048"),
        ("private/splits.yaml", "split: development", "split: holdout"),
        ("private/splits.yaml", "case_0004", "case_0002"),
        ("public/cases/case_0002/manifest.yaml", "evidence/ev-001.json", "../private/labels/case_0002.yaml"),
        ("public/cases/case_0002/manifest.yaml", "evidence_id: ev-002", "evidence_id: ev-001"),
        ("public/cases/case_0002/manifest.yaml", "availability: available", "availability: unavailable"),
        ("public/cases/case_0002/case.yaml", "case_0002", "case_0003"),
        ("private/knowledge-manifest.yaml", "Device evidence quota", "Changed heading"),
    ],
)
def test_semantic_checks_beyond_the_pin(
    release: Path, monkeypatch: pytest.MonkeyPatch, name: str, before: str, after: str
) -> None:
    dataset = release / "datasets"
    path = dataset / name
    old = sha256(path.read_bytes()).hexdigest()
    assert before in path.read_text()
    path.write_text(path.read_text().replace(before, after, 1))
    new = sha256(path.read_bytes()).hexdigest()
    index = dataset / INVENTORY
    index.write_text(index.read_text().replace(old, new))
    # Exercise validation beyond the inventory in this disposable copy only.
    monkeypatch.setattr(inputs, "APPROVED", sha256(index.read_bytes()).hexdigest())
    with pytest.raises(ValueError):
        load_bundle(release)


def test_corpus_selection(bundle: Bundle) -> None:
    manifest = mapping((ROOT / "datasets/private/knowledge-manifest.yaml").read_bytes())
    manifest["documents"].append({"document_id": "leak", "path": "docs/answers.md", "sha256": "", "sections": {}})
    with pytest.raises(ValueError, match="unapproved document"):
        sections(ROOT, manifest)
