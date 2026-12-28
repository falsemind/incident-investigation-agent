---
document_id: vinyl_listen.redis
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Redis and API request limits

## Check the effective backend

The Python settings default to Redis. The Compose backend defaults to process-local memory. Check `INBOUND_RATE_LIMIT_BACKEND` for the running API and verify the dependency from its network context.

Redis mode requires `INBOUND_RATE_LIMIT_REDIS_URL` and a positive timeout. `INBOUND_RATE_LIMIT_REDIS_TIMEOUT_SECONDS` defaults to 0.25 seconds for connect and socket waits. Record only the selected backend, hostname, port and safe policy settings.

**Sources**

- `backend/app/core/config.py:11` · `Settings`
- `docker-compose.yml:107` · `services.backend`
- `backend/app/core/rate_limit.py:251` · `build_rate_limiter`

## General inbound policy

The middleware applies a default budget of 300 requests per 60 seconds. The exact POST paths `/api/v1/identify` and `/api/v1/identify/jobs` use 30 requests per window. The text and cover-art job routes use the default policy. Health paths bypass this check.

With `INBOUND_RATE_LIMIT_REDIS_FAIL_OPEN` enabled, a Redis exception produces a warning and an allowed result. The remaining count resets to the policy limit for that result. With fail-open disabled, the exception propagates. A denied budget returns HTTP 429.

Disabling `INBOUND_RATE_LIMIT_ENABLED` bypasses this middleware. Route dependencies still run.

**Sources**

- `backend/app/core/rate_limit.py:305` · `resolve_rate_limit_policy`
- `backend/app/main.py:90` · `rate_limit_middleware`
- `backend/app/core/rate_limit.py:204` · `RedisRateLimiter.acquire`

## Device evidence quota

Live collection and wantlist import sessions, username submission, client release import and marketplace evidence have a separate quota check. It uses the same configured backend and fails closed. Authenticated requests require a valid `X-Client-Installation-Id` UUID.

The dependency checks three budgets per minute. It allows 180 requests per account, 120 per installation and 6,000 globally. It checks them in account, global and installation order.

| Observation | Interpretation |
|---|---|
| 422 with a missing or invalid installation code | Installation header validation failed. |
| 429 `rate_limited` | A quota denied the operation. Check which limiter returned the response. |
| 503 `quota_unavailable` | The device check could not obtain a quota decision. |

The device error handler sets `Retry-After` to 60 seconds for 429 and 503. General rate-limit headers can accompany a later device rejection. Check the response code, route and timestamp together.

The device check runs before the session handler on both of these GET routes.

- `/api/v1/collection/import-sessions/active`
- `/api/v1/integrations/discogs/wantlist/import-sessions/active`

Once the handler runs, it returns 200 with an active session or 204 when the lookup finds none. See [import progress and expiry](job_lifecycle.md).

**Sources**

- `backend/app/main.py:72` · `app.state.device_evidence_rate_limiter`
- `backend/app/api/discogs_device_security.py:15` · `device_evidence_rate_limit`
- `backend/app/main.py:176` · `device_import_exception_handler`
- `backend/app/api/routes/discogs_device.py:33` · `import_router.active`
- `backend/app/api/routes/integrations.py:73` · `save_discogs_username`
- `backend/app/api/routes/releases.py:299` · `import_client_discogs_release`
- `backend/app/api/routes/crate_digger.py:130` · `get_marketplace_reference`, `put_marketplace_reference`
