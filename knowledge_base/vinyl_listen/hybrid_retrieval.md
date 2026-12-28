---
document_id: vinyl_listen.hybrid_retrieval
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Cover-art retrieval and ranking

## Follow the concurrent branches

The API prepares a CPU OpenCLIP worker and a Qdrant client when cover-art identification is enabled. A ready worker accepts image bytes while the OCR branch extracts identifiers. The OCR branch searches local records, snapshot metadata and eligible external candidates.

If backend OCR fails, the service can search with identifiers supplied by the device. Cancellation interrupts the pipeline. Check worker readiness and the OCR outcome separately.

`IDENTIFY_COVER_ART_VISUAL_TIMEOUT_SECONDS` defaults to 30 seconds. The deadline starts when visual work is submitted. OCR can consume part of that interval. Qdrant has its own 10-second default client timeout.

**Sources**

- `backend/app/services/cover_art_identify_runtime.py:43` · `start_cover_art_identify_runtime`
- `backend/app/services/cover_art_query_embedding_worker.py:615` · `_initialize_cpu_worker`
- `backend/app/services/cover_art_identify_service.py:408` · `CoverArtIdentifyService._identify`
- `backend/app/services/cover_art_identify_service.py:270` · `CoverArtOcrCandidateBranch._search_candidates`
- `backend/app/core/config.py:11` · `Settings`

## Explain missing or ambiguous candidates

The retriever checks the visual index contract before querying Qdrant. It validates returned point IDs, scores and payloads. The candidate union groups evidence by Discogs release ID. It hydrates metadata from the active snapshot or uses available fallback metadata. Candidates without usable metadata can drop out.

The ranker rejects strong barcode contradictions. It removes OCR support when fields fail to match. A candidate can survive through other evidence. Similar cover images can represent several releases.

**Sources**

- `backend/app/services/cover_art_visual_retriever.py:112` · `CoverArtVisualRetriever.retrieve`
- `backend/app/services/cover_art_candidate_union.py:255` · `CoverArtCandidateUnion.build`
- `backend/app/services/cover_art_hybrid_ranker.py:211` · `CoverArtHybridRanker.rank`

## Read the result and warnings together

| Output | Meaning |
|---|---|
| `unverified_visual_candidates` | All returned candidates rely on the visual branch. Verify the pressing independently. |
| `same_cover_multiple_releases` | Several releases share cover evidence. |
| `visual_retrieval_unavailable` | Another branch supplied candidates despite a visual failure. |
| `visual_index_unavailable` | Visual work failed and the union had no fallback candidates. |
| `identify_no_candidates` | The union was empty after successful visual work, or ranking rejected every candidate. |

Use queue, embedding, Qdrant, OCR and ranking timings to locate slow stages. A worker timeout and an empty successful query have different evidence.

**Sources**

- `backend/app/services/cover_art_identify_service.py:408` · `CoverArtIdentifyService._identify`
- `backend/app/services/cover_art_hybrid_ranker.py:211` · `CoverArtHybridRanker.rank`
- `backend/app/schemas/identify.py:55` · `IdentifyResultWarning`, `IdentifyDecisionState`
- `backend/app/services/identify_job_service.py:1086` · `_map_exception_to_failure`
- `backend/app/services/cover_art_identify_runtime.py:121` · `get_cover_art_identify_runtime_status`
