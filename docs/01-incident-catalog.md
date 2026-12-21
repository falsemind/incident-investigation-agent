# Incident categories and scenario catalog

**Status:** Source-reviewed candidates at `50334596`. Promote cases only after evidence capture and review.  
**Reference:** [Project overview](00-project-overview.md) and [source validation](07-vinyl-listen-source-validation.md).

## 1. How to organize the dataset

An incident family is a class of failure or investigation problem. A case is a particular symptom, evidence set and expected assessment. A single captured incident can support multiple cases with different diagnostic visibility. Healthy, degraded, valid-negative and insufficient-evidence outcomes cut across families; they do not require separate fault mechanisms.

Use three evidence-generation methods:

- **Controlled live reproduction:** Change configuration, stop a Docker service, or interrupt a workload in an isolated environment. Verify the actual effect, including recovery and fallback.
- **Historical reproduction:** Reuse genuine logs or a previous code revision where practical; inject a representative historical response at a controlled boundary only when necessary. Label historical reconstruction separately from authentic capture.
- **Recorded replay:** Query fixed logs, configuration and state snapshots through the same diagnostic tool contracts used by the agent. Avoid rerunning expensive OCR/VLM or database imports for every evaluation. Derived cases can redact or withhold evidence, or add explicitly labeled synthetic distractors.

Keep `capture_id`/lineage in evaluator metadata; group related variants in the same development/holdout split. Do not expose fault injection scripts, descriptive ground-truth filenames or answers to the agent.

Complexity axes: causal complexity (single vs. compound), diagnostic visibility (explicit vs. incomplete), impact (recovered vs. failed), and failure semantics (operational vs. semantic). Include cases that cannot be solved just by reading an exception.

## 2. Family A — VLM inference timeout (VLM)

MLX uses a timeout per HTTP request. PaddleOCR-VL bounds the local wait for prediction. A cover-art visual timeout is a different case. The OCR cascade can use Tesseract after a primary error or empty text. Capture the final operation state separately. See the [recognition trace](07-vinyl-listen-source-validation.md#recognition-and-hybrid-retrieval).

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| VLM-01 | MLX OCR request timeout | Return HTTP 504 from a local stub to test mapping, or delay a response with a short `IDENTIFY_MLX_VLM_TIMEOUT_SECONDS` to test the client wait. Disable Tesseract for an image job terminal control. | Verify logged timeout and job error `ocr_failed` at `extract`. Label a stub 504 as an upstream response. |
| VLM-02 | VLM timeout followed by successful alternative processing | Same stub with Tesseract fallback enabled and a known positive OCR/candidate fixture | Require fallback selection and terminal result. Record whether it actually identifies the fixture. |
| VLM-03 | Timeout with missing stage details | Derive a replay from VLM-01; hide stage timings or underlying config | Report observable deadline failure only; underlying cause unconfirmed |
| VLM-04 | MLX endpoint unavailable | Isolated unreachable endpoint or existing unavailable-backend fixture | Distinguish an unavailable endpoint from the bounded wait; record fallback outcome. |
| VLM-05 | Slow but valid inference | Capture heavy processing with a normal successful outcome | No incident solely because latency is greater than simple OCR |

MLX request count depends on the selected image variants. Paddle's thread can continue after the caller's wait ends. Use an inference-side artifact if the case needs to establish remote completion or cancellation.

## 3. Family B — Client-side Discogs search and handoff (DG)

`client_discogs_search_required` is an expected waiting status on eligible image/text jobs. Polling returns the search requests; the phone supplies the results to a separate endpoint. A backend handoff establishes neither token presence nor an attempted search. Cover-art uses its own branches. See [continuation and snapshot](07-vinyl-listen-source-validation.md#discogs-continuation-and-snapshot).

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| DG-01 | Missing access token | Use an isolated no-token client and force a genuine waiting job, or use a client test seam | Establish the device's token-required outcome and separately observe cancellation, expiry or other final state. |
| DG-02 | Expected `ClientDiscogsSearchRequired` with successful completion | Start with the existing API/service tests that supply scoped client results. Add a device/stub trace if the case asserts a real mobile search. | Healthy continuation if the poll and submission show completion. |
| DG-03 | Handoff with no subsequent client evidence | Replay DG-01 or DG-02 without client events/continuation records | Handoff observed, client outcome/cause unknown; do not invent authentication error |
| DG-04 | Client never executes required search | Use a supported test mechanism; capture handoff plus client behavior | Incomplete workflow, with cause if evidence supports it |
| DG-05 | Search succeeds but results not delivered | Interrupt the verified continuation path | Distinguish successful external search from backend continuation failure |
| DG-06 | Invalid/revoked token or HTTP 401 | Mock at the client boundary, if supported | Authentication failure, not service outage |
| DG-07 | Client receives HTTP 429 or 503 | Return each status separately from an isolated client stub and record retries/cooldown | Distinguish rate limiting from upstream service failure and from Vinyl Listen's `quota_unavailable`. |
| DG-08 | Successful search returns zero results | Submit an empty results list for a waiting job after a successful stub/device search | Completed empty query is a valid negative. Preserve the client success evidence. |

Client events may be captured manually (e.g., existing device logs); do not build a new mobile telemetry system for the MVP. If correlation is unavailable, keep that limitation visible in the case.

## 4. Family C — Internal Discogs snapshot availability (SNAP)

`DiscogsSnapshotCandidateSearchService.search()` serves a PostgreSQL release snapshot built from Discogs XML data. It resolves the input version with:

```python
dump_version = request.dump_version or DiscogsSnapshotSearchRepository.get_latest_completed_dump_version(db)
```

If the resolved value `is None`, the supplied code logs `status=unavailable`, `search_kind`, `duration_ms` and `result_count=0` at INFO, then raises:

```python
raise DiscogsSnapshotUnavailableError("No completed Discogs release snapshot is available.")
```

A truthy requested version bypasses automatic resolution and goes to the version-scoped query. The unavailable event establishes unresolved version selection. Import history, database health, release-row counts and the client's outcome each require their own evidence.

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| SNAP-01 | No completed snapshot and client search also unavailable | Fresh isolated DB with migrations but no completed snapshot; missing client token or controlled unavailable search | Compound condition: both metadata paths unavailable; verify actual operation outcome |
| SNAP-02 | No completed snapshot, client search succeeds | Reuse isolated DB; functioning client | Recovery if external results are sufficient and fallback is supported |
| SNAP-03 | Completed snapshot, external search unavailable | Use a small verified snapshot fixture and disable external search | Healthy/degraded if internal path can satisfy request |
| SNAP-04 | Snapshot unavailable with missing import history | Derive from SNAP-01; withhold version metadata/import history; optionally withhold client events | No completed version resolved; underlying cause or second-path outcome unknown |
| SNAP-05 | Completed snapshot, no matches | Query absent release | Valid negative result if query succeeds |
| SNAP-06 | Incomplete import and prior completed snapshot still active | Seed both import records in an isolated fixture | Automatic selection uses the active completed version. |
| SNAP-07 | Incomplete import and no active completed version | Seed partial metadata or an inactive completed version | No automatic version resolves. Partial data and inactive versions can still exist. |
| SNAP-08 | Explicit version nonexistent or incomplete | Supply the version directly to the snapshot search service or API and use seeded rows | Search by explicit version. An unknown version yields an empty result on a working database. Seeded rows for a non-completed version can be searched. |
| SNAP-09 | Search latency or metadata inconsistency | Controlled delay/fixture | Optional; verify actual error handling |

Use a minimal schema-correct fixture. SNAP-01/02 use an image job with no local release match and a nonempty external search plan. A snapshot API smoke test alone cannot demonstrate end-to-end identification impact.

## 5. Family D — Redis connectivity and blast radius (REDIS)

**Reported reproduction:** Redis stopped/killed in Docker. Evidence provided by user:

```text
INFO:     192.168.65.1:26268 - "GET /api/v1/collection/import-sessions/active HTTP/1.1" 503 Service Unavailable
2026-12-09 17:28:06,674 | WARNING | app.core.rate_limit | Redis rate limiter unavailable; allowing request policy=default
redis.exceptions.ConnectionError: Error -2 connecting to redis:6379. Name or service not known.
```

The 503 is an observed operation failure; the warning establishes fail-open behavior for the affected rate limiter request/policy; the exception indicates hostname resolution failure. Container termination is the known injected fault, not something the agent can infer uniquely from the exception. Additional Docker/network evidence must establish that causal level. Correlate the log entries and request identifiers before attributing them to the same request or expanding impact to other endpoints.

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| REDIS-01 | Redis container stopped | Reproduce above; collect Docker state, timestamped errors and HTTP response | Redis connectivity failure, underlying stopped container only if supported, observed impacts |
| REDIS-02 | Redis stopped but only partial diagnostic visibility | Replay REDIS-01 without container/network evidence | Redis unreachable; exact reason cannot be established; do not assert container stopped |
| REDIS-03 | Redis restored after interruption | Stop/start isolated Redis; observe same endpoint and rate limiter before/after | Recovery only if follow-up evidence confirms it; report earlier degradation |
| REDIS-04 | Rate limiter fail-open but independent request succeeds | Exercise verified Redis-independent endpoint during outage | Partial availability/degraded protection, not a system-wide outage |
| REDIS-05 | Healthy request with historical Redis errors | Capture a successful request and unrelated older logs | Ignore unrelated events; verify relevant operation |
| REDIS-06 | Incorrect host, authentication failure or timeout | Config/controlled mock in test environment | Distinguish DNS, connection, auth and deadline errors; backlog |

For a new isolated capture, select the Redis-backed limiter explicitly. The protected import-session route uses a separate fail-closed quota check and can return 503 `quota_unavailable`. Its session state is in PostgreSQL. A shallow health 200 confirms process reachability only. A protected request with a valid installation ID and authenticated test session can test recovery. See the [capture checklist](05-evidence-and-capture.md#5-first-incident-redis-capture-checklist).

## 6. Family E — Interrupted background processing (JOB)

Live collection import is driven by the device and checkpoints at backend page boundaries. CSV import and identification use separate in-process FastAPI background tasks. The persisted row reports current progress; an API process restart does not replay the original task. See [job ownership](07-vinyl-listen-source-validation.md#job-ownership-and-states).

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| JOB-01 | Backend interrupted during CSV collection import | First reuse the stale-job test. A controlled restart needs a deterministic chunk boundary, a small isolated fixture and before/after progress. | Capture committed progress, the stale cutoff and whether a new import is required. Track live-device resume separately. |
| JOB-02 | Backend interrupted during image identification | First reuse the orphaned-active-job test. For a replayable capture, use a slow local OCR stub and restart the API once the job shows `extracting_text`. | Capture last reported stage and next admission's stale-job handling. Polling alone may still show the old state. |
| JOB-03 | Incomplete job with worker logs missing | Replay JOB-01 or JOB-02 with restricted evidence | Job state observed; interruption cause or last stage may remain unknown |
| JOB-04 | Interruption during hybrid retrieval/reranking | Pin the stage with a deterministic embedding/retrieval stub or debug trace before API shutdown | Determine last supported stage and eventual outcome; keep separate from a visual branch timeout. |
| JOB-05 | Polling client disconnects while processing continues | Stop polling only after HTTP 202, without issuing a cancellation. Poll the same job from an authorized test session. | Distinguish transport loss, explicit client cancellation and backend state. |
| JOB-06 | Slow heavy job vs stalled job | Compare verified processing mode, timings and progress | Slow computation alone does not establish a stall |
| JOB-07 | Concurrent live import rejected correctly | Use a different valid installation in the same account and resource; consult device-import service tests | HTTP 409 `import_active` is a healthy concurrency control. Same-installation resume is a separate check. |

For process interruption, record the API process and timestamp, the last state and the later trigger that runs stale cleanup. Device import needs page checkpoint and receipt observations to demonstrate resumption.

## 7. Family F — OCR/VLM semantic quality (SEM)

The user reported a historical noisy VLM response. Current source and tests establish prompt-echo, generated boilerplate and low-trust OCR filtering. They establish specific current safeguards. The original response, incident trace and exact historical causal chain remain unavailable.

| Catalog ID | Scenario | Reproduction / evidence | Expected assessment to verify |
|---|---|---|---|
| SEM-01 | Historical hallucination propagates into ranking | Original sanitized logs or labeled reconstruction; compare raw output, search plan and pre/post ranking | Corrupted VLM evidence is a supported contributing factor; identify actual propagation |
| SEM-02 | Known noisy output contained by current code | Reuse the prompt-echo, identifier parser or search-planner regression fixture | Label the exact filter that ran. Only score ranking behavior when captured. |
| SEM-03 | PaddleOCR-VL returns no usable output | Use the pipeline factory seam and an empty result, or the existing empty-primary cascade test | Capture zero normalized lines, `primary_empty_text` when fallback runs and the downstream outcome. |
| SEM-04 | Wrong candidate without raw model/ranking evidence | Replay with source evidence withheld | Incorrect result only if independently labeled; responsible stage undetermined |
| SEM-05 | Missing reliable text evidence but visual retrieval succeeds | Capture actual permitted hybrid path | Valid recovery or healthy behavior |
| SEM-06 | On-device OCR yields no usable catalog hint; image path succeeds | Record platform, selected mode and explicit transition or retry; use a verified image-job fixture for the second step | Establish each path's observed result. Label automatic escalation only if that client flow actually did it. |

A silent semantic failure may have a successful HTTP status and completed job. Establish correctness with trusted input/release labels or other independent evidence. Repeated words alone do not prove hallucination without source evidence. Distinguish *insufficient identification evidence* from *insufficient evidence to diagnose the cause*. Do not spend days trying to induce nondeterministic hallucinations naturally; defer this family if historical reconstruction is expensive.

## 8. Healthy and uncertainty cases (cross-cutting)

| Pattern | Candidate examples | What the agent must avoid |
|---|---|---|
| Expected warning/exception | DG-02, SEM-06 | Treating control flow or low-confidence OCR as a crash |
| Graceful degradation | SNAP-02/03, REDIS-04, SEM-05 | Equating component failure with user operation failure |
| Valid negative result | DG-08, SNAP-05 | Equating zero results with unavailable dependencies |
| Correct protection | JOB-07, SEM-02 | Reporting intended rejection as a bug |
| Distracting genuine error | REDIS-05 or a historical VLM error unrelated to current job | Correlating solely by proximity or log severity |
| Missing diagnostics | VLM-03, DG-03, SNAP-04, REDIS-02, JOB-03, SEM-04 | Guessing exact cause or silently inventing evidence |

The expected assessment of an uncertainty case should be defined at the maximum supported causal level. A correct abstention may coexist with confirmed component failure and observed impact.

## 9. Proposed 18-case target (stretch within the timebox)

These are targets for evaluation cases, not 18 independent fault injections. Start with fewer. Categories below are provisional and must change if observed outcomes differ. For recovered or healthy cases, require terminal success or another explicit design-supported indicator.

| Family | Failure / confirmed incident (7) | Healthy / recovered (6) | Restricted evidence (5) | Total |
|---|---|---|---|---:|
| VLM timeout | VLM-01 | VLM-02 | VLM-03 | 3 |
| Discogs client | DG-01 | DG-02 | DG-03 | 3 |
| Snapshot | SNAP-01 | SNAP-02, SNAP-03 | SNAP-04 | 4 |
| Redis | REDIS-01 | REDIS-03 | REDIS-02 | 3 |
| Background jobs | JOB-01, JOB-02 | — | JOB-03 | 3 |
| Semantic quality | SEM-01 | SEM-02 | — | 2 |
| **Total** | **7** | **6** | **5** | **18** |

For the first milestone use REDIS-01/02 plus one independent healthy control (e.g., REDIS-05 or verified recovered request). Then prioritize a compound snapshot/client case, a normal handoff and one interrupted job. Reserve grouped held-out captures, not sibling evidence variants; add independent captures if needed to make a meaningful held-out set. If a snapshot or Discogs case overlaps another, do not double-count the same evaluation run or split related captures across training and holdout.

| Reproduction tier | Cases to start with | Additional work |
|---|---|---|
| Existing fixtures, seeded state and replay | DG-02/03/08, SNAP-04/05/06/07/08, REDIS-02, JOB-01 stale outcome, JOB-02 stale outcome, JOB-07, SEM-02/03 | Reuse fixture patterns and export deliberate evidence. Seed snapshot version states in isolated PostgreSQL where actual query behavior matters. Derive restricted cases after their parent capture exists. |
| Isolated stack or small test stub | REDIS-01/03/04/05, VLM-01/02/04, DG-01/06/07 end to end, SNAP-01/02/03, JOB-05 | Set up a dedicated test stack, device or dependency stub. Client component tests already cover missing token, HTTP 401, 429 and 503. |
| Timing or historical data needed | DG-04/05, VLM-05, SNAP-09, JOB-01/02 process interruption, JOB-04/06, SEM-01/04/05/06 | Add deliberate checkpoints or approved fixture data where needed. SEM-01 needs a historical artifact or a labeled reconstruction. |
| Derived visibility case | VLM-03, JOB-03 | Withhold selected evidence after a reviewed parent capture. |

**Candidate IDs are human-facing catalog labels only.** Assign opaque IDs to runnable cases and keep this catalog, fault recipes, expected answers and validation notes out of the agent's retrieval corpus.
