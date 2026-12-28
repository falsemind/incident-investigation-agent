---
document_id: vinyl_listen.diagnostics
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Reading API logs and health signals

## Scope the reported operation

Start with the reported method, route, platform and time window. Compare access entries for that operation before, during and after the reported time. Keep the original timestamp and clock source. The application formatter omits a time-zone offset.

Use shared request IDs when available. A time-based match needs the same route, method and status. Record competing matches. A nearby warning can belong to another concurrent request.

For a protected read, compare its outcome with a general authenticated read such as `GET /api/v1/collection/folders`. Record response codes and selected retry headers. Keep credentials, peer addresses and personal identifiers out of excerpts.

For the active collection session lookup, HTTP 204 means the account has no active session. Check the [route contract](job_lifecycle.md) before treating an empty response as an error.

**Sources**

- `backend/app/core/logging.py:7` · `setup_logging`
- `backend/app/main.py:90` · `rate_limit_middleware`
- `backend/app/api/routes/collection.py:80` · `list_collection_folders`
- `backend/app/api/routes/discogs_device.py:33` · `import_router.active`

## Interpret health and quota messages

`GET /api/v1/health/` checks process reachability. `GET /api/v1/health/runtime` reports required dependencies, limiter configuration and identification status. The limiter entry describes configuration. The MLX check verifies service configuration. Dependency reachability needs a time-matched observation.

A Redis PING from the service tests local responsiveness. A hostname lookup from the backend tests name resolution. A successful protected read exercises the operation through both quota checks. Compare the three observations over the same interval.

The warning `Redis rate limiter unavailable; allowing request` describes an admission decision under the logged policy. Check the exception for the failed operation. Use the actual HTTP exchange to establish its effect. See [request limits](redis.md).

**Sources**

- `backend/app/api/routes/health.py:17` · `health_check`
- `backend/app/api/routes/health.py:24` · `runtime_health_check`
- `backend/app/core/runtime_dependencies.py:19` · `get_runtime_dependency_statuses`
- `backend/app/core/rate_limit.py:204` · `RedisRateLimiter.acquire`

## Trace asynchronous work

Match `Identify job started`, `Identify job failed` and `Identify job completed` using a consistent pseudonym for `job_id`. Compare the error code, duration and last persisted state. Report an unknown queue depth when `queued_jobs` is null.

Cover-art debug events carry `trace_id` and `event` when debug logging is enabled. Check the trace value before joining it to a job. Runtime stage metrics summarize recent work across jobs.

**Sources**

- `backend/app/services/identify_job_service.py:182` · `IdentifyJobService`
- `backend/app/api/routes/health.py:53` · `get_identify_operations_status`
- `backend/app/services/cover_art_identify_service.py:408` · `CoverArtIdentifyService._identify`
- `backend/app/services/cover_art_identify_runtime.py:121` · `get_cover_art_identify_runtime_status`
