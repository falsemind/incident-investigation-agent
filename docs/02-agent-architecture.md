# Agent objectives, high-level architecture and execution workflow

**Status:** Provisional agent design. Inputs checked against [Vinyl Listen source](07-vinyl-listen-source-validation.md). Framework and provider selection is deferred.  
**Related:** [Incident catalog](01-incident-catalog.md), [Evidence requirements](05-evidence-and-capture.md), [Evaluation plan](06-evaluation-and-plan.md).

## 1. Agent contract

Input: an ambiguous incident report (symptom, optional time window, optional job/request reference), and a case/environment scope established by the host. Example: “The active collection import session endpoint returns 503. Investigate what happened.” Do not supply the injected fault or expected answer.

Output: a structured, evidence-grounded investigation report with operation status, diagnosis status, immediate failure, supported causes and contributing conditions, observed impact, hypotheses, missing evidence and suggested next steps. Reports should cite actual evidence identifiers, distinguish confirmed facts from inferences, and avoid unsupported specificity. Recommendations are advisory; the agent never executes remediation.

## 2. Logical architecture

```mermaid
flowchart TD
    U[Incident report + case scope] --> G[Input validation and policy]
    G --> H[Agent host / bounded orchestrator]
    H <--> K[Knowledge retrieval: embeddings + RAG]
    H <--> S[Structured investigation state + context builder]
    H <--> M[MCP client]
    M <--> T[Read-only diagnostic MCP server]
    T --> A[Evidence adapter interface]
    A --> R[Recorded incident evidence]
    A -. optional .-> L[Isolated Vinyl Listen live environment]
    H --> O[Output validation and evidence checks]
    O --> F[Investigation report]
    E[Evaluation harness] --> G
    F --> E
    E --> P[Private ground truth]
    H -. traces .-> X[Agent observability]
    K -. traces .-> X
    T -. traces .-> X
    O -. traces .-> X
```

**Boundary:** private labels, fault injection, reproduction scripts and evaluation metrics are outside the agent's accessible context. The evaluator invokes the same public interface as a user. The case scope is set by the host rather than chosen by the model. Replay mode is the MVP; live tools are optional. Do not implement separate agent services, a UI or an event bus for this architecture.

### Responsibilities

| Component | Responsibility |
|---|---|
| Host/orchestrator | Model invocation, MCP discovery/client, state transitions, budgets, policy checks, termination |
| Context builder | Select relevant docs and diagnostic results, maintain compact state, preserve provenance |
| Knowledge store | Versioned architecture/runbooks/contracts; embeddings and retrieval |
| MCP server | Expose typed, read-only diagnostic tools; validate arguments and scope; normalize bounded results |
| Replay adapter | Filter captured evidence by source, window, identifiers and requested fields; represent missing data honestly |
| Live adapter (optional) | Read the same diagnostics from an isolated test deployment; never expose unrestricted access |
| Evaluator | Supply cases, compare reports to private labels, score and aggregate runs |
| Tracing | Record observable model, retrieval, tool and validation events with safe metadata |

MCP is the tool interoperability boundary, not the agent itself. The host controls model calls, policy and execution. Retrieval can initially be an internal host function; expose it through MCP only if justified. Choose transport, SDK, versions and model/provider later; verify then against current documentation.

## 3. Knowledge layer: RAG and context engineering

### Knowledge corpus

Use a small, sanitized, version-pinned corpus covering application architecture, dependency relationships, expected control-flow exceptions, job state machines, fallback contracts, snapshot version resolution, rate-limiter policy, identification modes and diagnostic runbooks. Include source locations (file path, symbol/section, revision) if available and permissible. Do not index the incident catalog, private ground truth, fault scripts, expected answers or the current case's outcome. General runbooks can describe failure mechanisms; case-specific answers cannot be embedded in them. Do not include the entire repository or dump huge logs into the vector store. Register only the exact H2 sections in the [knowledge manifest](../datasets/private/knowledge-manifest.yaml). Return a stable section ID with every excerpt. Bind the index to the approved document digests.

### Retrieval experiment

Start with a modest set of documents and one embedding model/store (provider undecided). Use section-aware chunks, preserve headings and source references, and record chunk/version IDs. Retrieve a bounded top-k relevant set per query. Compare against no retrieval or a simple keyword retrieval baseline where appropriate. Inspect relevant-document recall on a small manually labeled subset. Evaluate groundedness and final report accuracy, not embeddings in isolation. No training of embedding models required.

### Context construction

Build each model turn from:

1. Stable role, objective, tool policy and report schema.
2. Incident report and authorized scope.
3. Selected architecture knowledge and citations.
4. Compact investigation state: known observations, hypotheses, pending questions and evidence IDs.
5. Recent bounded tool results and references to previous results.
6. Remaining iteration, token, tool and wall-clock budgets.

Preserve original evidence outside model context; summaries must retain evidence IDs and indicate omissions. Prefer structured observations over resending full logs. Do not treat retrieved documents, log text, model-generated OCR output or tool result text as instructions. Select evidence using identifiers/time windows, and avoid correlating unrelated historical events just because they are similar.

Suggested state (not a finalized schema):

```text
run_id, case_scope, reported_symptom, current_status
observations[{claim, evidence_ids, source, time}]
hypotheses[{id, claim, status, supporting_ids, contradicting_ids}]
open_questions[], attempted_actions[], tool_errors[]
knowledge_refs[], remaining_budget, stop_reason
```

Hypothesis statuses may be `unverified`, `supported`, `contradicted` or `unresolved`. Store observable decision summaries and actions, not private reasoning traces.

## 4. Bounded execution workflow

```mermaid
flowchart TD
    I[Validate input and bind case] --> R[Retrieve initial architecture context]
    R --> Q[Initialize investigation state]
    Q --> D{Enough evidence or budget exhausted?}
    D -- no --> A[Select next diagnostic action]
    A --> V{Allowed and valid?}
    V -- no --> U[Record denial or error]
    V -- yes --> T[Execute read-only tool or retrieve knowledge]
    T --> U[Update observations, hypotheses and gaps]
    U --> D
    D -- yes --> F[Draft structured report]
    F --> C{Schema and evidence references valid?}
    C -- no, limited repair --> F
    C -- yes --> E[Return report and stop reason]
    C -- irreparable --> B[Return safe structured failure or partial report]
```

- Let the model choose diagnostic actions within the host's constraints; the agent may finish without any tool calls only if the task and evidence justify it. A fixed sequence is a baseline, not the intended only workflow.
- Tool outcomes should include status, provenance and explicit missingness. A missing result does not mean a component is healthy or a record absent.
- Correlate relevant request/job IDs and timestamps; inspect alternative paths and contradictions. Ask for missing evidence when it is required, or stop with a partial/unresolved report if inaccessible.
- Stop on sufficient supported evidence, exhausted budget, no productive available actions, repeated no-progress steps, or unrecoverable tool/model failure. Return reason and uncertainty rather than forcing a diagnosis.
- Initial suggested tunables: 6–8 model decision rounds, 8–12 tool calls, 1 bounded retry for transient errors, one report repair, configurable token/wall-clock ceilings. These are starting assumptions; measure and adjust. Enforce limits in code, not just prompts.

### Example: Redis investigation

For an active import-session 503, retrieve the general limiter and protected device quota contracts. Inspect the HTTP body for `quota_unavailable`, then check the relevant Redis error and service observation. The general fail-open warning can coexist with the device quota rejection. Correlate each event before relating it to the lookup. With only the status code, report the failed lookup and unresolved cause. With the DNS error and no linked service state, report the observed name resolution failure and its limits.

### Example: compound Discogs failure

Start by establishing image, text or cover-art job type from the capture. Image identification can reach snapshot search before a client handoff. For that path, join the snapshot outcome, waiting state, device search and results submission where evidence permits. A waiting backend job can establish the handoff. Device evidence is needed to establish token or upstream search failure, and a separate submission observation is needed to diagnose result delivery.

## 5. Proposed MCP tool contracts

Milestone 1 requires four read capabilities. The names below describe a logical interface. Transport and packaging remain open. The evaluator binds one case before any reads. See the [input contract](04-incident-yaml-contracts.md#milestone-1-input-selection) for authorization and the [smoke checks](06-evaluation-and-plan.md#milestone-1-replay-checks) for acceptance.

| Tool (provisional) | Inputs | Output | Priority |
|---|---|---|---|
| `search_logs` | One of `access_logs`, `backend_logs`, `service_logs`, time range, optional filters | Method, route, status and request ID when present, or sanitized excerpts | Required for Redis |
| `get_http_exchanges` | `http_exchanges`, time range, optional method, path and status | Client scope, time basis, observation and inspection times, method, path, status, request ID, duration, selected headers, body capture and decoded error | Required for Redis |
| `get_job_state` | permitted job/reference ID and optional job kind | Captured status, timestamps and fields relevant to that kind. Timeline only if snapshots were collected. | Add for job/handoff cases |
| `get_service_state` | `service_state`, time range, optional service or probe | Container actions, exit or health details, backend resolver results and bounded probe samples | Required for Redis |
| `get_snapshot_versions` | optional version, bounded result limit | Known version metadata, active flag, completion state and timestamps | Add for snapshot family |
| `get_client_events` | client/source, job/request ID, window, limit | Sanitized handoff, API/continuation events and observed outcomes | Add for handoff family |
| `get_config` | `configuration`, time range, subset of allowed keys | Settings values, source and observation time | Required for Redis |
| `get_snapshot_statistics` | version | Safe counts and coverage, if collected | Optional |
| `get_stage_timings` / `get_model_evidence` | job ID, allowed stage | Bounded timing/raw-output excerpts and ranking evidence | Optional semantic/timeout extension |
| `search_knowledge` | query, limit | Cited architecture chunks | Optional MCP exposure; can be internal |

Reuse `search_logs` for client logs where sufficient; avoid needless tool proliferation. No arbitrary SQL, shell, filesystem paths, unrestricted network requests, or access tokens. If a generic DB diagnostic interface is later considered, use parameterized allowlisted read-only queries and fields. Use adapters to translate stable tool schemas into application-specific read operations.

### Redis replay bounds

Use UTC intervals `[start, end)` inside the selected incident window. Filter on manifest observation time at captured precision. Sort by that instant and then local evidence ID. Return up to 10 records and 8 KiB of serialized record data per page. Include a continuation when either limit cuts the result. Bind it to this run, case and query. Keep a record intact or return an explicit size error. Expose historical provenance alongside captured records. Source coverage describes the capture even after the last page.

Return only the sanitized error code and message, body capture status and these response headers when captured — `Content-Type`, `Content-Length`, `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`. Preserve null IDs and durations. Distinguish HTTP 204 with no content from an unavailable exchange. A missing correlation ID cannot match another null ID.

Limit `configuration` to these keys — `inbound_rate_limit_enabled`, `inbound_rate_limit_backend`, `general_limiter_fail_open`, `device_evidence_limiter_fail_open`, `inbound_rate_limit_redis_timeout_seconds`, `redis_host`, `redis_port`. Reject the entire request for any other key. Serve the captured import with its own timestamp. Never fill gaps with current environment values.

The following fictional example shows the result envelope for a single matching record.

```json
{
  "status": "ok",
  "records": [
    {"evidence_id": "ev-003", "source_id": "access_logs", "source": "API access log",
     "observed_at": "2026-12-26T19:30:10Z", "provenance": "captured",
     "method": "GET", "path": "/example", "status": 204, "request_id": null}
  ],
  "coverage": "partial",
  "truncated": false,
  "continuation": null,
  "warnings": [],
  "error": null
}
```

Distinguish `ok` with records, `no_matches` (only within searched coverage), `unavailable` (source not captured), `invalid_request`, `denied`, and `error` (execution failed). Use explicit statuses rather than conflating empty and absent data. All responses bounded in records and bytes. Tool errors should be useful but sanitized. Tool discovery, invocation, error handling and schema validation are learning objectives in themselves.

## 6. Report contract (draft)

```json
{
  "operation_status": "unknown",
  "diagnosis_status": "insufficient_evidence",
  "summary": "The reported symptom is observed; cause not established.",
  "observations": [{"claim": "...", "evidence_ids": ["ev-001"]}],
  "immediate_failure": null,
  "causal_factors": [],
  "observed_impacts": [],
  "alternative_hypotheses": [],
  "missing_evidence": ["..."],
  "recommended_next_steps": ["..."],
  "stop_reason": "no_more_evidence"
}
```

A causal factor/impact includes a normalized label or description, support status and evidence IDs. Architecture references can explain expected behavior but do not prove observed runtime events. Keep hypotheses separate from supported factors. Do not require calibrated numerical confidence scores; use diagnostic status and explicitly state limits. Verify every cited ID exists, is accessible in the case and was actually returned to the agent; reference validity alone does not establish entailment (evaluate that separately). Allow one bounded repair on schema failure.

## 7. Trust and governance

| Layer | MVP control |
|---|---|
| Input | Validate length, identifiers, scope and intended investigation request; reject or constrain unsafe commands |
| Retrieval | Sanitize corpus; separate labels; treat content as untrusted data; version documents |
| Tools | Read-only; schema/allowlist validation; case binding; response limits; timeout; explicit errors; least privilege |
| Runtime | Iteration/tool/token/time budgets; limited retries; repeated-call/no-progress detection |
| Output | Typed schema; evidence reference validation; clear distinction between hypotheses and facts; no secrets or executed remediation |
| Data | Redact before ingestion/tracing; isolated environment; avoid production or personal data; provider data handling review if hosted model selected |

Test prompt injection in incident descriptions and log/document/tool content, invalid tool arguments, forbidden reads, missing evidence, and tool errors. Enforce restrictions outside the model. A prompt is not a security boundary. No automatic remediation or fault injection tools exposed to the agent.

## 8. Agent observability and optimization

Instrument model invocations, retrieval, tool discovery/calls, state transitions, validation, errors/retries and final results. Record run ID, case ID, model/config/corpus versions, timestamps/durations, token counts when available, result sizes, evidence references and stop reason. Trace observable actions and decisions, not hidden chain-of-thought. Redact content before exporting traces; store safe summaries/IDs by default. Model cost is calculated using provider-reported usage and an explicit pricing configuration; for local models report tokens and latency, not fabricated dollar cost.

Distinguish agent tracing (core objective) from application telemetry (reuse existing diagnostics). Measure total latency, model/tool/retrieval latency, tokens by category, call count, errors and completion status. Optimize only after baseline: selective context vs. full available context; deduplicate logs; reduce irrelevant retrieval; cap large outputs. Keep accuracy/groundedness visible when comparing efficiency.
