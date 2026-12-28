---
document_id: vinyl_listen.snapshot_ingestion
version: '1.0'
source_repository: vinyl-listen-app
source_revision: '50334596d1fee9f23c5a2f99d3d65cc3d57c6660'
---

# Discogs snapshot imports and version selection

## Determine which release data a search used

The search service uses a supplied nonempty `dump_version` first. Otherwise it selects an active, completed release import. It orders eligible versions by completion time and then creation time, newest first. The selector reads import metadata.

An explicit version bypasses that selection. The repository searches rows in the requested version. A missing version can return an empty page. A version still being imported can expose rows through an explicit query.

Search gives catalog numbers a dedicated path. A numeric text query tries the exact release ID first. Other text can use full-text retrieval followed by fuzzy search. The repository requires PostgreSQL with `pg_trgm`.

**Sources**

- `backend/app/services/discogs_snapshot_candidate_search_service.py:69` · `DiscogsSnapshotCandidateSearchService.search`
- `backend/app/repositories/discogs_snapshot_search_repository.py:237` · `DiscogsSnapshotSearchRepository.get_latest_completed_dump_version`
- `backend/app/repositories/discogs_snapshot_search_repository.py:415` · `DiscogsSnapshotSearchRepository.search_candidates`

## Distinguish import completion from activation

A dry run parses the dump without creating an import record. A normal full import finishes as `staged`. Failed rows produce `completed_with_errors`. A clean limited import produces `completed_partial`. An aborted import can record `failed`.

Validation accepts staged versions and versions completed with errors. It checks for rows, the failure-rate ceiling and the minimum size relative to the active version when available. A partial import fails the status check.

Promotion selects a validated version, marks it `completed` and switches the active flag. An earlier completed version can serve during staging while it remains active. Rollback requires a retained completed version and explicit permission to promote it.

**Sources**

- `backend/app/services/discogs_snapshot_import_service.py:144` · `import_release_snapshot`
- `backend/app/services/discogs_snapshot_operations_service.py:53` · `DiscogsSnapshotOperationsService.validate_version`
- `backend/app/services/discogs_snapshot_operations_service.py:110` · `DiscogsSnapshotOperationsService.promote_version`, `prune_version`
- `backend/app/repositories/discogs_snapshot_repository.py:80` · `DiscogsSnapshotRepository.activate_import`

## Check coverage and retention

Match the version in `Discogs snapshot import finished` to `Discogs snapshot promoted`. Compare active status, row counts and search filters. The search event `Discogs snapshot query finished` distinguishes `unavailable` from `completed` with zero matches.

The refresh runbook retains a previous completed snapshot for rollback. Pruning rejects active, running and already pruned versions. Verify the stored versions before attributing missing results to a refresh.

**Sources**

- `backend/app/services/discogs_snapshot_candidate_search_service.py:69` · `DiscogsSnapshotCandidateSearchService.search`
- `backend/app/services/discogs_snapshot_import_service.py:144` · `import_release_snapshot`
- `backend/app/services/discogs_snapshot_operations_service.py:110` · `DiscogsSnapshotOperationsService.promote_version`, `prune_version`
- `docs/operations/discogs-snapshot-refresh.md:7` · `Retention Policy`, `Rollback`
