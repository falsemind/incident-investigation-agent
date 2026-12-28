# Incident Investigation Agent — project overview

**Status:** Provisional design, reviewed against Vinyl Listen source on 2026-12-14  
**Reference application:** Vinyl Listen  
**Timebox:** 3–4 weeks  
**Source baseline:** `dev` at `50334596d1fee9f23c5a2f99d3d65cc3d57c6660`. Deployment settings and incident outcomes require their own runtime evidence.

## 1. Purpose

Build a small, evidence-driven AI incident investigation assistant that investigates an existing application using its documentation, operational evidence and constrained diagnostic tools. The primary objective is practical AI/LLM engineering experience and a portfolio project supporting Senior SDET, AI Automation Engineer, and SWE roles focused on developer tooling/test infrastructure. The assistant is not an autonomous remediation system.

Research question: **How effectively can an agent investigate failures in a software system using only application knowledge, operational evidence and bounded diagnostic tools, and how does autonomy affect correctness, cost and reliability?**

The Vinyl Listen backend and, where necessary, Android/iOS diagnostic evidence provide a real reference environment. Do not build a new application or a synthetic multi-service stack. Keep the agent repository independent; use adapters to isolate application-specific diagnostic details. Reuse existing test infrastructure, configuration, Docker services and application behavior. Avoid changes to production code unless a small, reviewed diagnostic improvement is essential.

## 2. Learning objectives and scope

| Layer | MVP objective | Concrete learning artifact |
|---|---|---|
| Knowledge | Context engineering, embeddings, RAG | Versioned documentation corpus, retrieval with citations, explicit state and context budget |
| Capabilities | Tool calling, MCP, bounded agent loop | Read-only MCP server and host/client; tool discovery and schemas; iterative evidence collection |
| Trust | Guardrails, evaluation, observability | Input/tool/output checks; reproducible cases; evidence-aware scoring; execution traces |
| Efficiency | Tokens, cost, latency | Per-run measurements, one or two controlled comparisons |

Priority: understand retrieval, context construction, tool contracts, state, stopping criteria and evaluation rather than accumulate frameworks. Fairness in this engineering domain is primarily consistent treatment of equivalent evidence across incident types and descriptions; do not claim demographic fairness without a relevant dataset. Explicit security and robustness tests are in scope.

### MVP boundaries

- One agent, one investigation workflow, one retrieval pipeline, one MCP server; local CLI or minimal API, no polished UI required.
- Approximately 3–5 initial diagnostic tools; add optional tools only when a verified incident requires them.
- First vertical slice: one Redis incident with full and reduced evidence plus a healthy control. Then expand to 10–18 evaluation cases if time permits. Six incident families are a candidate catalog, not a commitment to reproduce every mechanism.
- Prefer replay of recorded evidence for repeatable evaluation. Live capture is for incident generation and an optional demo; live MCP investigation is a stretch goal.
- Read-only investigation; no production access, automatic restart, arbitrary shell execution, unbounded SQL, autonomous fault injection or remediation.
- Defer multi-agent systems, fine-tuning, Kubernetes, Terraform, cloud deployment, comprehensive application telemetry and production-grade multi-tenancy. Model/provider, embedding, vector store, agent framework, MCP SDK/transport, evaluation and tracing tools are deliberately undecided.

## 3. Verified reference application boundaries

| Area | Behavior at the reviewed revision |
|---|---|
| Runtime | FastAPI runs under Uvicorn. The checked-in Compose stack includes PostgreSQL, Redis and profile-selected Qdrant. The default MLX/VLM endpoint points outside Compose. |
| Identification | Android ML Kit and iOS Vision can produce client text evidence. The backend has separate image, text and cover-art job endpoints. Cover-art combines OCR and OpenCLIP/Qdrant retrieval, then ranks available candidates. |
| Metadata | Standard image jobs check local releases and then the PostgreSQL Discogs snapshot before requesting eligible live client search. Text jobs have a separate search order. Cover-art has its own search and ranking flow. |
| Discogs | Live identification search is a mobile continuation. The account token is optional, and a handoff can occur without one. The backend still handles credential and quota coordination and can receive client-produced results. |
| Job ownership | Identification persists status in PostgreSQL and executes work through FastAPI background tasks. Collection import uses a mobile runner and backend session coordination. Diagnose each using its own lifecycle. |
| Redis | The Android capture shows the general limiter warning alongside two protected 503 responses. The device quota check can reject a request when Redis is unreachable. Exact warning attribution remains open. |
| OCR/VLM | MLX HTTP request timeout, Paddle prediction wait and hybrid visual deadline are separate boundaries. Current tests cover examples of OCR noise filtering. The exact historical model response remains unavailable. |

Use the [source validation notes](07-vinyl-listen-source-validation.md) for file, symbol and configuration references. The [catalog](01-incident-catalog.md) records the reproduction tier and evidence needed for each candidate.

## 4. Investigation outcomes

Distinguish system outcome from diagnostic certainty. A component can fail while the user operation succeeds; a valid search can return no results; an actual failure may be visible but its cause not establishable. Report both dimensions:

- Operation status: `failed`, `degraded`, `recovered`, `healthy`, `valid_negative_result`, `in_progress`, or `unknown`.
- Diagnosis status: `confirmed`, `partial`, `insufficient_evidence`, or `not_applicable` (e.g., no incident).

The assistant should identify supported causes, contributing conditions, immediate errors, impact, alternative hypotheses and missing evidence. It must not infer the exact injected cause when the available evidence only establishes a symptom or immediate cause.

## 5. Deliverables and reading order

| Document | Content |
|---|---|
| [01 — Incident catalog](01-incident-catalog.md) | Candidate families, reproduction options, initial dataset |
| [02 — Agent architecture](02-agent-architecture.md) | Knowledge layer, execution flow, MCP tools, guardrails and observability |
| [03 — Repository structure](03-repository-structure.md) | Proposed code/data boundaries and milestones for scaffolding |
| [04 — Incident YAML contracts](04-incident-yaml-contracts.md) | Public case, evidence manifest and private evaluation labels |
| [05 — Evidence and capture](05-evidence-and-capture.md) | Required diagnostic inputs, redaction and capture procedure |
| [06 — Evaluation and implementation plan](06-evaluation-and-plan.md) | Experiments, rubric, capture gates and provisional implementation sequence |
| [07 — Vinyl Listen source validation](07-vinyl-listen-source-validation.md) | Architecture, lifecycle, defaults, log events, test seams and review gaps |
| [08 — Milestone 1 review](08-milestone-1-readiness-review.md) | Approved development cases, corpus fingerprints, scoring limits and replay acceptance |
| [YAML examples](templates/README.md) | Parseable draft templates and a provisional Redis example |

Agent contracts and case IDs remain proposals. Use source and test evidence to select cases, then use captured runtime evidence to approve each expected outcome.
