---
document_id: vinyl_listen.identification
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# How a scan reaches identification

## Identify the submitted input

Android's catalog-number camera action uses ML Kit and submits recognized lines. Label text and cover art use the photo path. In processing, supplied text takes precedence, cover-art mode selects hybrid identification, and other photos start image jobs.

On iOS, barcode mode uses barcode lookup. Cover art submits a normalized image. Other image modes use Vision to recognize text before submitting lines and an optional catalog number. Record the platform, selected mode and submitted input type.

**Sources**

- `android-app/app/src/main/java/com/example/vinyllistenapp/ui/screens/CaptureRecordScreen.kt:142` · `CaptureRecordScreen`
- `android-app/app/src/main/java/com/example/vinyllistenapp/ui/screens/ProcessingScreen.kt:218` · `ProcessingScreen`
- `ios-app/VinylListenApp/Features/Identification/IdentificationImaging.swift:99` · `recognize`
- `ios-app/VinylListenApp/Features/Identification/IdentificationFlowModel.swift:248` · `IdentificationFlowModel.run`

## Follow the matching backend branch

Under `/api/v1/identify`, the asynchronous create routes accept work with HTTP 202. Follow the returned job reference to determine its outcome.

| POST suffix | Search behavior |
|---|---|
| `/jobs` | Preprocess the image, extract signals and parse identifiers. Rank local matches first. A local miss can lead to snapshot search, then an eligible device search. |
| `/text/jobs` | Parse submitted lines and selected identifiers. After a local miss, build external search steps directly. |
| `/cover-art/jobs` | Run visual retrieval alongside OCR and client evidence. Merge and rank the available candidates. |

The snapshot can also enrich local matches. Missing a standalone snapshot search event is consistent with text submission or an early local match.

**Sources**

- `backend/app/api/routes/identify.py:247` · `create_identify_job`, `create_text_identify_job`, `create_cover_art_identify_job`
- `backend/app/services/identify_service.py:107` · `IdentifyService.identify`
- `backend/app/services/identify_job_service.py:922` · `IdentifyJobService._identify_text`
- `backend/app/services/cover_art_identify_service.py:408` · `CoverArtIdentifyService._identify`

## Interpret the outcome

A job in `client_discogs_search_required` has work for the device. Inspect the requested searches, client action and results submission. A completed job may contain zero candidates. Verify the right release independently when assessing accuracy.

For failures, compare `error.code` and the failed step with the last reported stage. In cover-art mode, inspect warnings and the decision state even when processing completes.

**Sources**

- `backend/app/services/identify_job_service.py:898` · `IdentifyJobService._await_client_discogs_search`
- `backend/app/services/identify_job_service.py:1086` · `_map_exception_to_failure`
- `backend/app/schemas/identify.py:349` · `IdentifyJobStatus`
- `backend/app/schemas/identify.py:55` · `IdentifyResultWarning`, `IdentifyDecisionState`
