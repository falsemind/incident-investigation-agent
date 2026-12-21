# Incident YAML templates

These files are offline authoring examples. Copy the generic case, manifest and label templates to the eventual dataset locations in [the YAML contracts](../04-incident-yaml-contracts.md). The Redis example preserves the report privately and records unavailable evidence sources. Populate the artifacts and review labels after capture. Keep this directory outside the retrieval corpus.

- `case.template.yaml` — public symptom and optional scope.
- `manifest.template.yaml` — replay evidence inventory.
- `labels.template.yaml` — private reproduction and assessment.
- `redis.case.yaml`, `redis.manifest.yaml`, `redis.labels.yaml` — provisional Redis case. Draft expectations remain unscored until evidence IDs resolve to records in the manifest.
- `redis-restricted.labels.yaml` — conceptual variant with infrastructure state withheld. Create its public case and manifest after reviewing the full capture. Mark withheld sources unavailable and omit their artifacts.
