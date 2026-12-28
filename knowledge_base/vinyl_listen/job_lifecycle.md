---
document_id: vinyl_listen.job_lifecycle
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Job ownership, polling and recovery

## Import sessions driven by a device

The phone fetches Discogs pages and uploads them to an import session. The API checks for competing imports for the same account and resource. A conflict returns HTTP 409 with `import_active`.

The session starts as `active` with a 24-hour expiry. Compare `received_pages`, `last_contiguous_page` and `page_checksums` before resuming. Both clients recheck the accepted boundary page. The server applies staged data after verifying completeness. A changed remote page can produce `remote_changed`.

The client reads `GET /api/v1/collection/import-sessions/active` or `GET /api/v1/integrations/discogs/wantlist/import-sessions/active`. Each route returns 200 with the session or 204 when no active session exists. A 204 alone cannot establish how a prior import ended. Check its saved status for `completed`, `cancelled`, `remote_changed` or `expired`.

**Sources**

- `backend/app/api/routes/discogs_device.py:33` · `import_router.active`
- `backend/app/api/routes/collection.py:36` · `router.include_router`
- `backend/app/api/routes/integrations.py:41` · `router.include_router`
- `backend/app/services/discogs_device_import_service.py:106` · `DiscogsDeviceImportService.create`
- `backend/app/services/discogs_device_import_service.py:221` · `DiscogsDeviceImportService.upload`, `complete`
- `android-app/app/src/main/java/com/example/vinyllistenapp/data/api/DeviceDiscogsIntegration.kt:98` · `DeviceDiscogsIntegration.runImport`
- `ios-app/VinylListenApp/Features/Collection/CollectionSyncCoordinator.swift:556` · `CollectionSyncCoordinator.run`

## Collection CSV imports

The upload route schedules a FastAPI background task. A collection CSV job moves from `queued` to `running`. Processing commits progress in chunks of 500 rows by default. Compare processed and failed counts with the last update.

A normal finish yields `completed` or `completed_with_errors`. A caught processing exception can produce `failed`. A later status read or new submission can mark stale work `expired`. Defaults are 30 minutes of inactivity and a six-hour lifetime. Committed chunks may survive a process exit.

**Sources**

- `backend/app/api/routes/integrations.py:112` · `create_discogs_collection_import_job`
- `backend/app/services/discogs_collection_import_service.py:197` · `DiscogsCollectionImportService.process_job`
- `backend/app/repositories/discogs_collection_import_job_repository.py:67` · `DiscogsCollectionImportJobRepository.expire_stale_active`

## Identification jobs

Poll `GET /api/v1/identify/jobs/{job_id}` for the latest status, cancellation flag, result and error. `client_discogs_search_required` remains active while the client gathers results. Terminal states are `completed`, `failed`, `canceled` and `expired`.

Admission checks client and global capacity. New admissions can expire active rows last updated before service startup or beyond the configured idle threshold. The default threshold is 900 seconds. A nonpositive value disables this cleanup. The separate 24-hour result lifetime can produce HTTP 410 on lookup.

**Sources**

- `backend/app/schemas/identify.py:349` · `IdentifyJobStatus`
- `backend/app/api/routes/identify.py:435` · `get_identify_job`
- `backend/app/services/identify_job_service.py:316` · `IdentifyJobService._create_admitted_job`
- `backend/app/services/identify_job_service.py:972` · `IdentifyJobService._expire_stale_active_jobs`
- `backend/app/services/identify_job_service.py:182` · `IdentifyJobService`
