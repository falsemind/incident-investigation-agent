# Incident YAML contracts and templates

**Status:** Proposed v0.1 contracts for authoring and replay; not a finalized schema.  
**See also:** [Evidence and capture](05-evidence-and-capture.md), [Evaluation plan](06-evaluation-and-plan.md).

## 1. Split the case into three documents

The earlier single-YAML example is useful for brainstorming but unsafe to pass to the agent because it mixes the reported symptom with the answer. Use three separate YAML documents. The public case supplies input; the manifest describes only available sanitized evidence; the private label records the injection and expected assessment. In actual runtime, the host binds the case ID and supplies only permitted inputs; diagnostic records are returned through tools when requested.

| Document | Audience | Contents |
|---|---|---|
| `case.yaml` | Host/agent input | Opaque ID, reported symptom, optional window and correlation ID |
| `manifest.yaml` | Replay adapter | Available sources, evidence IDs, relative paths, coverage, schema/provenance |
| `labels/<case_id>.yaml` | Evaluator only | Reproduction, injected condition, observed/expected outcomes, evidence-aware scoring, lineage |

Templates and example YAML are linked below. Unknown values use `null` or explicit `unknown`; do not invent timestamps, version IDs or observed events. Proposed cases must be marked `draft` or `unverified`, not evaluated as established ground truth until captured and reviewed.

## 2. Public case template

```yaml
schema_version: '0.1'
case_id: case_0000
reported_symptom: 'Describe the externally observable issue without the answer.'
incident_window:
  start: null
  end: null
  timezone: null
correlation:
  request_id: null
  job_id: null
```

Only include symptom-time/identifier information a real reporter would know. Do not include incident family, fault mechanism, root cause, expected status, or descriptive IDs. `null` means unavailable or unspecified; the host may restrict search scope to the captured interval even if the user did not supply a window.

Keep application `request_id` null when absent. Use `job_id` only when the reporter has the actual scoped reference. Keep device- or branch-specific correlation fields in captured records unless available to the reporter.

## 3. Evidence manifest template

```yaml
schema_version: '0.1'
case_id: case_0000
sources:
  - source_id: backend_logs
    availability: available
    coverage: partial
    artifacts:
      - evidence_id: ev-001
        path: evidence/ev-001.jsonl
        format: jsonl
        provenance: captured
        observed_at: null
  - source_id: service_state
    availability: unavailable
    coverage: unknown
    artifacts: []
```

`availability`: `available`, `unavailable`. `coverage`: `complete` (for declared bounded scope only), `partial`, `unknown`. `provenance`: `captured`, `historical`, `reconstructed`, `synthetic` as appropriate. Derived variants record transformations privately; the agent should not receive an explanation of which evidence was deliberately removed or why. If a tool needs to report missingness, return `unavailable` or partial coverage, not the hidden answer. Evidence IDs should resolve to individual records or precise excerpts, not broad files without attribution. Restrict relative paths to the case directory.

Mark an artifact source `available` only after its files exist in the scoped case. Keep draft observables in private notes until each cited record can resolve. An unavailable source uses `artifacts: []`. Preserve HTTP response status/body, access logs, application logs and service observations as distinct records even when they share a case.

## 4. Private label template

```yaml
schema_version: '0.1'
case_id: case_0000
catalog_id: TBD
status: draft
capture_id: capture_0000
variant_of: null
reproduction:
  method: controlled_live
  steps: []
  restore: []
  application_revision: null
  injected_conditions: []
expected_assessment:
  operation_status: unknown
  diagnosis_status: insufficient_evidence
  observable_facts: []
  required_supported_factors: []
  optional_supported_factors: []
  observed_impacts: []
  unsupported_claims: []
  relevant_missing_evidence: []
  acceptable_next_steps: []
verification:
  reviewed: false
  notes: []
```

Causal factors and impacts can be lists of mappings: `label`, `evidence_ids`, `description`. Label IDs are scoring concepts, not mandatory phrasing in the report. For optional findings, only credit if supported. `unsupported_claims` means claims not established by the accessible evidence (even if true in evaluator ground truth); a clearly labeled hypothesis is not the same as an asserted fact. Record alternative sufficient evidence sets if multiple valid diagnostic paths exist; don't require a single call sequence.

Separate injected conditions from maximum supportable diagnosis. For a Redis stop with no Docker state, `injected_conditions` may record `redis_container_stopped`, but `required_supported_factors` should contain only hostname resolution/Redis unreachability if the logs support that. An assertion of container termination is unsupported in that variant. Record actual operation outcome independently of diagnosis status. For compound incidents, allow multiple required factors; for valid negative/healthy cases, required causes may be empty.

## 5. Example — reported Redis incident

See [Redis public case](templates/redis.case.yaml), [manifest](templates/redis.manifest.yaml), [private label](templates/redis.labels.yaml) and [restricted private label variant](templates/redis-restricted.labels.yaml). The manifest records unavailable sources because the excerpts have no replay artifacts. Draft label notes preserve the reported observations. An archived HTTP error, linked Redis evidence and timestamped service state are required before scoring the full case. Approve the restricted variant after verifying what remains supportable from its own visible records.

## 6. Case validation before execution

- Validate all three documents and schema versions; IDs match; public case and manifest must not contain private fields. Evidence files exist and parse; identifiers are unique and traceable to source records.
- Reject paths escaping the case root; validate format and source/time scope; remove secrets and answer-leaking filenames.
- Verify required supported factors and impacts have at least one accessible evidence set. Cases with intentionally missing evidence must not require an unsupported causal conclusion.
- Ensure actual observations and expected labels match current code and reproduction. Record revision and capture provenance. If data is missing, mark draft rather than silently fabricating it.
- Maintain grouped lineage in evaluator-only metadata; related cases remain in one split. Use held-out captures for generalization experiments.

Future implementation may use typed Python models or a JSON Schema validator. Choose once report and evidence contracts have been tested on the first cases; no schema framework has been selected here.
