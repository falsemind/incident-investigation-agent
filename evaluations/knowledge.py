"""Offline verification of the approved knowledge sections. No ranking or model calls."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from incident_agent.replay import Trace

from .inputs import mapping, require, verified


@dataclass(frozen=True)
class Section:
    citation: str
    revision: str
    digest: str
    text: str
    references: tuple[str, ...]


def sections(root: Path, manifest: dict[str, Any]) -> dict[str, Section]:
    documents = manifest["documents"]
    result: dict[str, Section] = {}
    seen: set[str] = set()
    paths: set[str] = set()
    for entry in documents:
        name, path, digest = entry["document_id"], entry["path"], entry["sha256"]
        require(name not in seen and path not in paths and "#" not in name, "duplicate knowledge input")
        seen.add(name)
        paths.add(path)
        require(path.startswith("knowledge_base/vinyl_listen/") and path.endswith(".md"), "unapproved document")
        raw = verified(root, path, digest).decode()
        front, content = raw.removeprefix("---\n").split("\n---\n", 1)
        require(raw.startswith("---\n"), "missing front matter")
        meta = mapping(front.encode())
        revision = manifest["source_revision"]
        require(
            meta
            == {
                "document_id": name,
                "version": manifest["document_version"],
                "source_repository": manifest["source_repository"],
                "source_revision": revision,
            },
            "knowledge metadata mismatch",
        )
        headings = list(re.finditer(r"^## (.+)$", content, re.MULTILINE))
        require([h[1] for h in headings] == list(entry["sections"].values()), "section mismatch")
        for i, key in enumerate(entry["sections"]):
            end = headings[i + 1].start() if i + 1 < len(headings) else len(content)
            body = content[headings[i].start() : end].strip()
            _, marker, refs = body.partition("**Sources**")
            references = tuple(line for line in refs.splitlines() if line.startswith("- "))
            require(bool(marker and references), "missing section sources")
            citation = f"{name}#{key}"
            result[citation] = Section(citation, revision, digest, body, references)
    require(len(seen) == 9, "unexpected document count")
    return result


def deliver(corpus: dict[str, Section], trace: Trace, citation: str) -> Section:
    """Record delivery, not mere membership in the approved corpus."""
    if citation not in corpus:
        raise ValueError("unknown section")
    trace.sections.add(citation)
    return corpus[citation]
