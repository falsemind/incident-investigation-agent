---
document_id: vinyl_listen.architecture
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Vinyl Listen service boundaries

## Where requests run

Android and iOS send account-scoped requests to the FastAPI backend under `/api/v1`. PostgreSQL stores collection data, import progress, identification jobs and the Discogs release snapshot.

The development Compose stack starts the API after PostgreSQL initialization, Redis health and Qdrant readiness checks pass. Check the effective profile when diagnosing startup. An API process can keep serving requests after a dependency becomes unreachable.

**Sources**

- `docker-compose.yml:107` · `services.backend`
- `backend/app/main.py:40` · `lifespan`
- `backend/app/api/router.py:21` · `api_router`

## Which work runs outside the API

The phone performs live Discogs searches and uploads import pages. FastAPI background tasks run identification and collection CSV imports in the API process. Database rows preserve progress across process exits.

Cover-art identification uses a CPU embedding subprocess and a Qdrant index. The MLX vision-language service has a separate HTTP boundary. The API lifespan also starts a Discogs retention worker.

**Sources**

- `backend/app/api/routes/identify.py:247` · `create_identify_job`, `create_text_identify_job`, `create_cover_art_identify_job`
- `backend/app/api/routes/integrations.py:112` · `create_discogs_collection_import_job`
- `android-app/app/src/main/java/com/example/vinyllistenapp/data/api/DeviceDiscogsIntegration.kt:98` · `DeviceDiscogsIntegration.runImport`
- `backend/app/services/cover_art_identify_runtime.py:43` · `start_cover_art_identify_runtime`
- `backend/app/services/cover_art_query_embedding_worker.py:615` · `_initialize_cpu_worker`
- `backend/app/services/discogs_retention_service.py:59` · `start_discogs_retention_worker`

## Which dependency owns the data

Redis coordinates request quotas. PostgreSQL stores the release cache and marketplace references. A route can depend on Redis for admission even when its data resides in PostgreSQL.

Use [Redis request policies](redis.md) to check admission. Use [job ownership](job_lifecycle.md) to identify which component advances an operation.

**Sources**

- `backend/app/models/discogs_release_cache.py:10` · `DiscogsReleaseCache`
- `backend/app/api/routes/crate_digger.py:130` · `get_marketplace_reference`, `put_marketplace_reference`
- `backend/app/main.py:72` · `app.state.device_evidence_rate_limiter`
