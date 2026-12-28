---
document_id: vinyl_listen.metadata_search
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Discogs search and client continuation

## Resolve the search source

Local releases, the PostgreSQL snapshot and live Discogs are separate sources. On an image search, a local or snapshot match can finish identification without a live query.

The snapshot candidate endpoint is `GET /api/v1/discogs-snapshot/candidates`. Supply search criteria. Missing criteria return 422. A missing default version returns 404. A successful query can return zero results.

The internal image lookup treats an unavailable snapshot or a query validation error as an empty candidate set. Other database failures can still propagate. Check [snapshot version selection](snapshot_ingestion.md) before attributing an empty response to missing data.

**Sources**

- `backend/app/services/identify_service.py:107` · `IdentifyService.identify`
- `backend/app/services/identify_service.py:323` · `IdentifyService._find_snapshot_candidates`
- `backend/app/api/routes/discogs_snapshot.py:32` · `search_discogs_snapshot_candidates`
- `backend/app/services/discogs_snapshot_candidate_search_service.py:69` · `DiscogsSnapshotCandidateSearchService.search`

## Resume a search on the device

The backend builds a search plan from available signals. An empty plan yields no external candidates. A nonempty plan raises `ClientDiscogsSearchRequired`. Synchronous identification maps this to HTTP 409 `device_discogs_required`. Asynchronous image and text jobs persist `client_discogs_search_required`.

The device reads `client_discogs_search_requests` from the poll response. It submits results to `POST /api/v1/identify/jobs/{job_id}/client-discogs-results`. The server checks ownership, expiry, cancellation, state and result limits before ranking. Empty results can complete a job. Repeating a completed submission returns the saved outcome.

**Sources**

- `backend/app/services/identify_service.py:306` · `IdentifyService._find_external_candidates`
- `backend/app/api/routes/identify.py:164` · `identify_release`
- `backend/app/services/identify_job_service.py:898` · `IdentifyJobService._await_client_discogs_search`
- `backend/app/api/routes/identify.py:466` · `submit_client_discogs_results`
- `backend/app/services/identify_job_service.py:837` · `IdentifyJobService.complete_with_client_discogs_results`

## Locate a mobile failure

Android gives the device search 30 seconds. iOS uses a separate polling deadline. Both clients can attempt cancellation after local errors. Distinguish search failure, failed submission and cancellation by their recorded stages.

A missing device token can stop a live request locally. Discogs HTTP 401 indicates a rejected token. Both clients handle 429 cooldowns and retry selected server failures. Check which service returned the status and whether retries succeeded.

**Sources**

- `android-app/app/src/main/java/com/example/vinyllistenapp/ui/screens/ProcessingScreen.kt:218` · `ProcessingScreen`
- `android-app/app/src/main/java/com/example/vinyllistenapp/data/api/DiscogsApiClient.kt:158` · `DiscogsApiClient.getJson`
- `ios-app/VinylListenApp/Features/Identification/IdentificationFlowModel.swift:335` · `IdentificationFlowModel.pollStates`
- `ios-app/VinylListenApp/Core/Repositories/DiscogsRequestCoordinator.swift:437` · `DiscogsRequestCoordinator.execute`
