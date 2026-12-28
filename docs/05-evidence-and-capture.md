# Vinyl Listen evidence requirements and capture guide

**Status:** Capture design reviewed against `50334596`. See the [source validation notes](07-vinyl-listen-source-validation.md) for owning files and symbols.  
**Objective:** Generate authentic, reproducible incident evidence with minimal changes to Vinyl Listen, then investigate through replay tools.

## 1. Two different kinds of data

**Knowledge corpus** explains how the system is designed to work. It is versioned, relatively stable and indexed for retrieval. **Runtime evidence** explains what happened in one particular execution. It is case-scoped, time-bounded, retrieved through tools and not mixed with the general knowledge corpus. Private fault recipes and ground truth are a third category that must never be exposed to the agent.

### Knowledge corpus inventory

| Priority | Topic | Source material to review/extract |
|---|---|---|
| P0 | Architecture and service boundaries | Current backend/mobile architecture, Docker/service definitions, dependencies and integration boundaries |
| P0 | Redis | Which operations require Redis; default rate-limit fail-open contract; error/HTTP mapping |
| P0 | Job lifecycle | Collection import and identification states, persistence, polling, interruption/recovery, concurrency rules |
| P0 | Identification | Simple on-device OCR vs advanced backend vs hybrid; actual branch conditions and processing modes |
| P0 | Discogs | Client authentication/search/handoff and backend continuation; internal snapshot version selection, availability, search policy |
| P1 | Model processing | OCR/VLM input/output contracts, deadlines, validation, fallback and error handling |
| P1 | Hybrid retrieval | Visual embedding retrieval, candidate evidence, reranking, error propagation and negative results |
| P1 | Snapshot ingestion | Import completion semantics, version metadata, previous-version availability and data coverage |
| P1 | Diagnostics | Existing runbooks, correlation keys, log event meanings, normal vs exceptional behavior |

The [knowledge manifest](../datasets/private/knowledge-manifest.yaml) pins nine sanitized documents with 27 sections. Each section cites the owning code. Update the document version and verify its citations when the source changes. Keep runtime observations, catalog IDs, expected answers and design reviews outside retrieval.

## 2. Runtime evidence inventory

P0 = necessary to establish the initial case(s), where available; P1 = useful for later families. Not all sources are mandatory for every case. An unavailable source can itself create a valid restricted-evidence case.

| Evidence | What to capture | Priority / use |
|---|---|---|
| Backend logs | Raw sanitized lines or structured events; timestamp/timezone, component/logger, severity, message, exception/stack where needed | P0: all families |
| HTTP exchange | Method, route template, status, sanitized relevant response body, request duration, correlation ID | P0: symptoms and observed outcomes |
| Container/service state | Service name, running/stopped/health, observed time; relevant restart/events history; sanitized network/hostname information | P0 Redis; P1 interrupted jobs |
| Job state | ID, processing mode, status, last known stage, progress, timestamps, error code, attempt/recovery details where persisted | P0 jobs; P1 identification |
| Client logs | Android/iOS platform, handoff received, token-present boolean, search attempted/outcome, sanitized HTTP status, continuation evidence | P0 Discogs family |
| Snapshot state | Version(s), import status/completed timestamp, requested vs resolved version, safe counts if available | P0 snapshot family |
| Relevant configuration | Timeout/retry, endpoint hostname, Redis service alias, selected feature/processing mode; distinguish actual values from defaults | P0 when needed for cause |
| Stage timings | Start/end/duration, model request deadline, processing stage, retry/cancellation status if available | P1 VLM/jobs |
| OCR/VLM evidence | Sanitized input reference/hash, raw and normalized extraction, validation result, reliable identifier evidence | P1 semantic cases |
| Candidate/search evidence | Query/search plan, safe candidate IDs and counts, before/after rerank order/scores, actual selected candidate if relevant | P1 semantic cases |
| Independent correctness evidence | Verified record/release identity, expected job behavior, code contract and known ground truth | P1 semantic/healthy controls; private expected labels not exposed |
| Recovery evidence | Follow-up request, container state and final job status, changed config if relevant | P1 restored/recovered cases |
| Metrics (optional) | Existing latency, errors, queue/progress measurements | Only if already useful; no full telemetry stack |

### Verified sources and capture limits

| Source | Available evidence | Capture gap |
|---|---|---|
| Backend/Uvicorn | `backend/app/core/logging.py` configures timestamped text logs. Access logs show method, path and status. App events may include `job_id`, stable error code and duration. | No universal request ID or offset in the app formatter. Retain original timestamp and a separate Compose transport timestamp if available. Record the HTTP response through the test caller. |
| Redis and Docker | General warning/traceback, typed device quota error, Compose `redis-cli ping` healthcheck and Docker state/events. | Health endpoints do not establish Redis availability. Collect timestamped service and network observations, effective configuration and paired operation probes. |
| Identification and CSV jobs | The status API and PostgreSQL store the current row, timestamps, result/error and progress. Identification has `cancel_requested_at` and `expires_at`; CSV has row counts and error details. | No durable per-stage history or task replay. Poll and record snapshots during execution. Label the status as the last reported stage. |
| Device import and handoff | Import API exposes page checkpoints/receipts. Identify poll returns handoff requests and accepts results keyed by job. Android/iOS have local handling for token/search errors. | Device attempts and backend submissions lack a shared durable transcript. Record both in one controlled run and preserve the same masked `job_id` where available. |
| Snapshot | Query logs show `status`, `search_kind`, duration and result count. Successful logs add `dump_version` and `has_more`. SQL metadata holds active/completed versions; import and promotion log their own events. | `unavailable` does not capture the import history or prove why no version resolved. Record explicit request version, mode, active/completed rows and coverage separately. |
| VLM and hybrid | Selection/fallback logs, opt-in OCR artifacts, hybrid debug events and bounded aggregate timing counters. | Aggregate latency cannot establish one job's stage timing. Collect job-scoped observations and optional stub/service logs to justify per-request timing or remote completion. No independent release truth is built into these events. |

Do not capture full databases, whole Discogs dumps, broad source trees, or arbitrary container environment variables. Use small allowlisted exports. A point-in-time DB snapshot or service-state observation is not continuous history. Do not infer earlier state without timestamped evidence.

## 3. Correlation and normalization

Use the actual job UUID for polling and accepted continuation, and the import `job_id` for page receipt evidence. Treat a cover-art `trace_id` as local unless a shared record demonstrates a join. With timestamps alone, record clock/timezone, precision and known skew. Preserve raw time when the offset is unknown. An evidence ID locates an artifact. It does not establish a correlation between events.

Proposed normalized log record (illustrative, not Vinyl Listen's actual log schema):

```json
{"evidence_id":"ev-001","source":"backend","component":"app.core.rate_limit","observed_at":null,"raw_timestamp":"2026-12-09 17:28:06,674","timezone":null,"level":"WARNING","request_id":null,"job_id":null,"message":"Redis rate limiter unavailable; allowing request policy=default"}
```

Use JSONL for records and JSON for structured snapshots; YAML for case metadata. Store sanitized raw excerpts alongside normalized fields where needed. Return per-record IDs, source, time and coverage through the diagnostic tools. Avoid normalizing away distinctions such as `status=unavailable` vs zero results on a successful query, or expected exception vs terminal failure.

## 4. Minimal capture procedure

1. Confirm the application revision, code path, expected behavior and dependencies. Choose an isolated environment and a small test workload. Prepare recovery steps. Do not alter production/user data.
2. Capture a healthy baseline of the same or comparable operation if feasible. Record service states, job identifiers and request/response; preserve the time window.
3. Introduce the smallest controlled fault (configuration override, stop test container, mock a client dependency, or controlled interruption). Keep injection steps and actual injected condition in private metadata.
4. Execute a representative workload and capture the symptom, relevant logs, job state, configuration and dependency/client evidence while the condition exists. Check actual outcome instead of assuming a failure.
5. Restore the environment and verify its state. Record follow-up behavior if relevant. Use mocks for API rate limits; do not deliberately stress real external services.
6. Redact, normalize and validate the evidence; assign opaque case and evidence IDs. Record exact source, time, version, missing fields and provenance. Draft private labels and review them against code and observations.
7. Derive restricted/ambiguous variants from the same capture only as needed; remove all alternate evidence of the hidden cause. Mark lineage and transformations privately. Use a separate healthy capture or a verified recovered segment as a control. Keep related variants in the same evaluation split.
8. Load only the sanitized corpus and scoped public evidence into the agent runtime. Freeze the evidence bundle so model comparisons see the same data.

Use simple existing Docker, log capture and Pytest facilities; avoid building a comprehensive fault-injection harness. Code-level mocks or monkeypatches only affect their own process; if fault boundary is another process/client, use a verified fixture or service-level mock. Keep temporary source modifications on a disposable branch if necessary.

## 5. First incident: Redis capture checklist

The approved Android capture includes the protected GET `/api/v1/collection/import-sessions/active`, two typed failures, three empty successes, backend exceptions, controls and Redis lifecycle evidence. The [review](08-milestone-1-readiness-review.md) records the capture limits. Use the checklist below for future reproductions.

1. Start an isolated Compose project with `INBOUND_RATE_LIMIT_BACKEND=redis`, a URL resolving to its Redis service, and `INBOUND_RATE_LIMIT_REDIS_FAIL_OPEN=true`. Verify the backend and Redis are healthy before introducing the fault. Use an authenticated test account with a valid UUID `X-Client-Installation-Id`. An account with no active session gives a simple 204 baseline.
2. Save a baseline for the protected active-session route, `/api/v1/health/` and a general-limiter-only account read such as `GET /api/v1/collection/folders`. Keep each HTTP status, response body and `Retry-After` where present. Obtain the effective config without exporting credentials.
3. Stop only Redis in that project. Record the stop time, service identity and Docker state. Repeat the same probes. Expect the protected endpoint to return 503 `quota_unavailable` with `Retry-After: 60` under the verified quota failure path. Record the actual connection error. The historical DNS error is one possible observation.
4. Restore Redis and wait for `PING` or the healthcheck to pass. Repeat the same probe set against the same account. Record the successful protected lookup before labeling recovery.

| Capture | Why it matters |
|---|---|
| Existing container status before/while stopped/after recovery | Establish exact injected root cause and restoration if visible |
| Backend log window including 503, rate limiter warning, exception and request IDs | Establish immediate failure and correlation |
| HTTP response for affected endpoint (sanitized) | Establish functional impact |
| Safe Redis hostname/port configuration and service mapping | Distinguish DNS from auth or network timeout |
| Same endpoint after Redis restored | Verify recovery; do not infer it from restart alone |
| One verified Redis-independent operation, if easy | Test graceful degradation and blast radius |

The full case requires timestamped container and operation observations for a stopped-container diagnosis. The restricted case withholds exact stop evidence and retains the recorded connection error. A 503-only variant can establish HTTP impact. A typed `quota_unavailable` body can identify the immediate gate. Treat the general limiter warning as its own event where correlation is unproven.

## 6. Family-specific capture notes

| Family | Key extra evidence |
|---|---|
| VLM timeout | Actual configured deadline, request timing, stage/exception, job outcome, fallback evidence; whether remote inference completion is observable |
| Discogs handoff | Verified exception/response semantics, client request and result/continuation, token presence only, job outcome |
| Snapshot | Requested/resolved version, completion state, availability of other metadata sources, import history only if needed |
| Job interruption | Actual executing process, state before/after interruption, progress, persisted transitions and recovery outcomes |
| Semantic failure | Verified input/release identity, raw output, normalization/validation, query/ranking evidence; historical artifact or explicitly labeled reconstruction |
| Healthy controls | Evidence of successful final outcome, legitimate negative response or expected rejection; unrelated warnings remain distinguishable by time/ID |

## 7. Redaction, access and publication

Redact credentials (Discogs tokens, authorization/cookie headers, DB passwords, API keys), sensitive user data, collection history and unnecessary device/network identifiers before ingestion, model invocation or tracing. Avoid raw images unless necessary and legally shareable; use hashes or safe references in reports. Mask identifiers consistently when correlation is needed. Do not copy proprietary source or copyrighted album artwork into a public repository. Only share sanitized minimal excerpts and verified documentation that you are authorized to publish.

Keep raw working captures outside the agent-visible directory; keep redacted replay evidence separate from private labels. Inspect sample artifacts and trace exports for leakage. If using a remote model, verify provider data controls before sending any application evidence. Local execution does not remove the need for redaction or scope enforcement.

## 8. Capture gates before adapter design

- **Redis first slice:** The [approved cases](../datasets/private/milestone-1.yaml) cover the Android outage, a restricted view and a later successful refresh with historical errors. Keep the original draft outside the milestone. Preserve unknown request joins, device timings and pre-stop probe status.
- **Discogs and snapshot:** Capture both source outcomes when scoring a compound diagnosis. Backend-only tests can validate the handoff contract. A full diagnosis of device authentication, upstream errors or submission loss needs device-side evidence.
- **Job interruption:** Record the exact process or device action and the state immediately before and after it. Identify the poll or admission that observed or changed the stale state.
- **Timeout and semantic cases:** Use an owned local stub or test fixture. Score model-side completion, corrupted ranking or release accuracy only when the run includes the necessary evidence.
- **Future instrumentation decision:** First try existing test hooks, logs and status reads. Treat missing signals as case limits until a reviewed case demonstrates that a small diagnostic change is essential.
