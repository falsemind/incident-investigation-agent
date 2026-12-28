# Proposed repository structure

**Status:** Draft. Python-oriented layout reflecting existing experience; exact package/module names, dependency manager and frameworks to be selected later. Do not scaffold every module before the first working slice.

The [source validation notes](07-vinyl-listen-source-validation.md) and [milestone review](08-milestone-1-readiness-review.md) are evaluator references. The tree illustrates a possible implementation. The [approved inputs](../datasets/private/milestone-1.yaml) define the actual data boundary.

## 1. Independent repository

```text
incident-investigation-agent/
├── README.md
├── pyproject.toml                    # Dependencies/tool settings once selected
├── .gitignore
├── .env.example                     # Names/defaults only; no credentials
├── docs/
│   ├── 00-project-overview.md
│   ├── 01-incident-catalog.md
│   ├── 02-agent-architecture.md
│   ├── 03-repository-structure.md
│   ├── 04-incident-yaml-contracts.md
│   ├── 05-evidence-and-capture.md
│   ├── 06-evaluation-and-plan.md
│   ├── 07-vinyl-listen-source-validation.md
│   └── templates/                   # Authoring examples; NOT a retrieval corpus
├── src/
│   └── incident_agent/
│       ├── __init__.py
│       ├── cli.py                    # Investigation entry point
│       ├── config.py                 # Validated settings, budgets
│       ├── contracts.py              # Shared request/report/evidence contracts
│       ├── agent/
│       │   ├── orchestrator.py       # Bounded execution loop
│       │   ├── state.py              # Investigation state
│       │   ├── context.py            # Context construction/compression
│       │   └── policy.py             # Input/output checks and tool policy
│       ├── knowledge/
│       │   ├── ingest.py             # Chunking, metadata, indexing
│       │   └── retrieval.py          # Retrieval interface
│       ├── tools/
│       │   ├── client.py             # MCP client and discovery
│       │   ├── server.py             # MCP diagnostic server
│       │   ├── diagnostics.py        # Typed read-only tool handlers
│       │   └── adapters/
│       │       ├── replay.py         # First implementation
│       │       └── live.py           # Optional, not required for MVP
│       └── observability.py          # Tracing/usage abstraction
├── knowledge_base/                  # ONLY sanitized agent-accessible docs
│   └── vinyl_listen/
│       ├── architecture.md
│       ├── identification.md
│       ├── metadata_search.md
│       ├── job_lifecycle.md
│       └── diagnostics.md
├── datasets/
│   ├── public/                      # Case-scoped reports and replay evidence
│   │   └── cases/
│   │       └── case_0002/
│   │           ├── case.yaml
│   │           ├── manifest.yaml
│   │           └── evidence/
│   │               ├── ev-001.jsonl
│   │               └── ev-002.json
│   └── private/                     # Harness-only; exclude from agent runtime
│       ├── labels/
│       │   └── case_0002.yaml
│       ├── lineage.yaml             # Capture grouping and derivation metadata
│       ├── milestone-1.yaml         # Positive case list and inventory paths
│       ├── knowledge-manifest.yaml  # Document hashes and section IDs
│       ├── SHA256SUMS              # Paths relative to datasets/
│       └── splits.yaml             # Shared capture group
├── incident_lab/                   # Human/evaluator-only, no agent access
│   ├── capture/                     # Manual or small scripted capture helpers
│   └── recipes/                     # Reproduction and restoration notes
├── evaluations/
│   ├── runner.py                    # Calls public agent interface
│   ├── scoring.py                   # Evidence-aware rubric
│   └── experiments/                 # Controlled comparison configs
├── tests/
│   ├── unit/                        # Contracts, policy, state, scoring
│   ├── integration/                 # MCP and replay adapter
│   └── regression/                  # Selected stable investigation cases
└── runs/                            # Generated reports/traces/metrics; gitignored
```

This is a target layout, not generated code. Combine small modules during the first implementation; split only when responsibilities grow. Do not create a `live.py` stub or install additional infra just to match the tree.

## 2. Data and security boundaries

The Vinyl Listen repository, containers and database remain separate. The new repository contains sanitized diagnostic bundles and application documentation, not a copy of the product. Runtime sees only the scoped public case, allowlisted knowledge corpus and read-only tools. The evaluator sees private labels. Never index `docs/`, `incident_lab/`, `datasets/private/` or `runs/` into RAG. Authoring templates contain answers, so they are not knowledge documents.

A directory convention alone is not a security boundary: if using subprocesses, mounts or containerized execution, restrict accessible directories; do not give the model filesystem/shell tools. Do not pass private labels, fault metadata, descriptive filenames or variant IDs implying answers in prompts, tool metadata, logs or traces. Replay tools must enforce case scoping and reject traversal. Use opaque case/evidence identifiers. For a future public portfolio, sanitized labels may be published intentionally for reproducibility, but they still must be excluded from runtime and retrieval. Never publish proprietary source, secrets, personal data or unlicensed artifacts.

Suggested ignored material: `.env`, local credentials, private/raw captures, local vector indexes, temporary exports, generated traces/reports, and any dataset material not reviewed for publication. An example `.gitignore` can be added when the actual repo is scaffolded. No automated Git pushes or changes to Vinyl Listen are part of this draft.

## 3. First vertical slice (minimal files)

The first comparison needs all six [source types](02-agent-architecture.md#redis-replay-bounds), three isolated public views and the nine approved knowledge documents. Verify the [replay checks](06-evaluation-and-plan.md#milestone-1-replay-checks) before scoring.

Illustrative commands only (not implemented):

```bash
# Index sanitized architecture knowledge
incident-agent ingest --corpus knowledge_base/vinyl_listen
# Investigate one scoped recorded case
incident-agent investigate --case case_0002
# Compare configurations on a development split
python -m evaluations.runner --split development --config baseline
```

Replace these with actual entry points after selecting tooling. No need for Kubernetes, cloud services, or a web UI. Optionally use Docker Compose only where it reuses existing local services or provides meaningful isolation.
