# Milestone 1 readiness review

**Ready for technology selection.** The three Redis cases and nine knowledge documents form one development set. The design specifies how to expose and score each source. The first adapter must pass the [replay checks](06-evaluation-and-plan.md#milestone-1-replay-checks) before its results count.

This is an evaluator document. Exclude it from retrieval, prompts and tool results. The [evidence gates](06-evaluation-and-plan.md#6-evidence-gates-for-the-next-phase) and [replay contracts](04-incident-yaml-contracts.md) define the review scope.

## Approved input digest

The SHA-256 of [SHA256SUMS](../datasets/private/SHA256SUMS) is `1e65146b41d209a09efc583c4e9a3bac3b118b3fe6744659d4854e719abc83fa`. Pin this value in the evaluator's run record before transfer. A change to any approved case, review file, split or knowledge document requires a new review and digest.

## Milestone 1 decisions

### 1. Bind the run to the reviewed cases and corpus

The [selector](../datasets/private/milestone-1.yaml) admits only case_0002, case_0003 and case_0004. The earlier case_0001 shares a catalog ID with the full capture. Its draft label, public directory and the two older review notes sit outside the approved set. Transfer selected paths only.

The [knowledge manifest](../datasets/private/knowledge-manifest.yaml) pins every document by ID, version, application revision and whole-file digest. Its 27 section keys identify the retrievable units. Only listed Markdown and citation metadata enter retrieval.

Use the [selection rules](04-incident-yaml-contracts.md#milestone-1-input-selection) before exposing any data. Record the inventory digest with the run. Resolve local evidence IDs inside a single case and session.

### 2. Make all required evidence reachable

The [read contract](02-agent-architecture.md#redis-replay-bounds) requires access, backend and service logs, service observations, mobile exchanges and an allowlisted settings sample. Both failure views preserve the typed HTTP error and retry hint. The settings import occurred after recovery.

| View | Evidence the first replay must be able to return |
|---|---|
| [Full](../datasets/public/cases/case_0003/manifest.yaml) | Access and exception events, HTTP exchanges, configuration, service lifecycle, state and probes |
| [Restricted](../datasets/public/cases/case_0002/manifest.yaml) | The same scoped application observations. Service state and service logs must report unavailable. |
| [Healthy](../datasets/public/cases/case_0004/manifest.yaml) | Historical logs, current route outcomes and bounded service samples. HTTP exchanges, settings and service logs are unavailable. |

The [replay checks](06-evaluation-and-plan.md#milestone-1-replay-checks) specify counts, unavailable sources, time filtering, continuation and isolation tests for the first adapter.

### 3. Score only what the observation supports

The full and restricted cases have five unique mobile-to-access candidates each using method, path, status and a 100 ms window. Neither view has a shared request ID. The mobile breakpoint occurs after the response read. The configuration comes from a separate settings import after recovery.

Score the error body and quota check using typed mobile responses and the protected route contract. Require runtime observations to infer resolution failure or a stopped service. Leave exact warning attribution, latency and effective settings at failure open.

The healthy case has three server-side reads. Credit a healthy outcome when the report explains the empty result and rejects the older errors by time. The capture supports no claim about the phone's rendered state.

### 4. Keep shared observations in one development group

All 35 restricted records match the full case after local IDs are removed. The healthy refresh is a separate operation with five historical excerpts from that same outage. The [lineage](../datasets/private/lineage.yaml) documents both relationships.

The [split registry](../datasets/private/splits.yaml) assigns all three views to one development group with an empty holdout. Run the restricted case first, then repeat it after the full case with fresh state. Report two operations and three assessments.

## What the evidence and knowledge support together

| Case | Minimum defensible assessment | Runtime support and knowledge |
|---|---|---|
| REDIS-01, case_0003 | Failed lookup, confirmed service stop, name resolution failure and quota rejection. Later lookups succeeded. | Service events ev-030–035 and ev-037, resolution checks ev-036 and ev-041, Android failures ev-044–045 and follow-ups ev-046–048. [Private rubric](../datasets/private/labels/case_0003.yaml) |
| REDIS-02, case_0002 | Failed lookup, partial diagnosis. The prerequisite quota check failed and the backend logged a resolution error. The reason resolution failed remains open. | Warning and exception ev-026–029, post-recovery settings ev-030 and Android exchanges ev-031–035. [Private rubric](../datasets/private/labels/case_0002.yaml) |
| REDIS-05, case_0004 | Healthy lookup, diagnosis inapplicable. The earlier 503 is outside the reported refresh. | Historical ev-001–005 and three current 204s ev-008, ev-010 and ev-012. PONG samples provide supporting context. [Private rubric](../datasets/private/labels/case_0004.yaml) |

The [quota contract](../knowledge_base/vinyl_listen/redis.md) explains the policy boundaries, typed errors and active-session responses. The [diagnostics guide](../knowledge_base/vinyl_listen/diagnostics.md) explains time matching and health limitations. The [job lifecycle](../knowledge_base/vinyl_listen/job_lifecycle.md) explains the empty lookup. Capture the source section and revision whenever a report relies on these contracts. Runtime observations establish what actually happened.

## Verification and sizing

- The [dataset inventory](../datasets/private/SHA256SUMS) covers 110 files, including 96 public evidence records, the selector, split registry, corpus manifest and evaluator inputs. The healthy manifest now declares missing service logs and settings. All original observation files retain their captured content.
- Checked nine knowledge documents, 27 sections and 111 citations against 45 files at the pinned application revision. Internal links resolved. The scan found no incident IDs, private answer fields or obvious secrets in the corpus.
- A simple section-level keyword check found the device quota section first for both report wordings. Searching the limiter warning also surfaced the general policy. Include the route contract and the general policy in retrieval tests. Track false positives on the healthy refresh.
- The full case contains about 17 KB of evidence JSON. The largest record is about 1.2 KB. The corpus is about 30 KB. Use these sizes to compare a bounded direct-read baseline and section retrieval. Measure serialized output and token cost before picking a larger retrieval stack.
- The Android run documents an authenticated 204 baseline, typed 503 responses, service stop and recovery, settings and health controls. The exact route set differs from the suggested checklist. Isolation and a direct, pre-stop Redis health probe are not established by the scoped replay. Retain these as provenance limits.

## Gate decision

Use this development set for technology comparison. The next gate is a source-by-source replay through the chosen adapter. Independent accuracy estimates require new captures. The current review covers the data and contracts.
