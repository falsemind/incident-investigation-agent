---
document_id: vinyl_listen.ocr_vlm
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Reading text from a record image

## Choose the right OCR path

Optical character recognition (OCR) produces text lines for identifier parsing. `IDENTIFY_OCR_BACKEND` chooses the backend. Both `auto` and `mlx_vlm` use the configured MLX vision-language service. `paddleocr_vl` runs a Paddle pipeline. `tesseract` selects Tesseract directly.

MLX sends prepared image variants to the service and merges their lines. The default maximum is three variants. The normalizer parses structured output, removes repeated lines and filters recognized variant instructions. Nonempty text can still contain incorrect identifiers.

**Sources**

- `backend/app/pipelines/identification/ocr_backends.py:391` · `build_default_ocr_cascade`
- `backend/app/pipelines/identification/ocr_backends.py:112` · `MlxVlmOcrBackend.extract`, `_post_json`
- `backend/app/pipelines/identification/ocr_backends.py:920` · `_normalize_mlx_vlm_output`
- `backend/app/core/config.py:11` · `Settings`

## Locate the timeout

| Boundary | Default | Interpretation |
|---|---:|---|
| `IDENTIFY_MLX_VLM_TIMEOUT_SECONDS` | 30 s | Applies to each HTTP call. Several image variants can generate separate waits. |
| `IDENTIFY_PADDLEOCR_TIMEOUT_SECONDS` | 30 s | Bounds the wait for prediction after pipeline initialization. |

The MLX client maps a direct timeout and HTTP 408 or 504 to an OCR timeout. Other service errors take different exception paths. Paddle uses a future. A nonpositive Paddle timeout runs the call synchronously. A running prediction can continue after the caller stops waiting.

**Sources**

- `backend/app/pipelines/identification/ocr_backends.py:112` · `MlxVlmOcrBackend.extract`, `_post_json`
- `backend/app/pipelines/identification/ocr_backends.py:225` · `PaddleOcrVlBackend.extract`, `_run_with_timeout`
- `backend/app/core/config.py:11` · `Settings`

## Check selection and downstream impact

`IDENTIFY_OCR_TESSERACT_FALLBACK_ENABLED` defaults to true. The cascade tries Tesseract on an OCR backend error, timeout or empty primary text. A low-confidence reading alone does not trigger the fallback.

Compare the events `Running OCR fallback` and `OCR backend selected` with the job outcome. An unhandled extraction-stage failure can map to `ocr_failed`. For a wrong match, compare normalized identifiers with the expected release and ranked evidence. Use approved fixture references and counts. Raw label images and model prompts can expose private content.

**Sources**

- `backend/app/pipelines/identification/ocr_backends.py:356` · `OcrCascade.extract`
- `backend/app/services/identify_job_service.py:1086` · `_map_exception_to_failure`
- `backend/app/core/config.py:11` · `Settings`
