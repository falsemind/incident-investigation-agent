# Implementation plan

Start with one question. Can a language model explain a failed request without inventing a cause when service evidence is missing?

Build one working investigation at a time. Keep the previous version runnable so you can measure what the next change buys. These are proposed experiments. The [replay contract](04-incident-yaml-contracts.md#milestone-1-input-selection) governs every version.

| Phase | What changes | What to compare |
| --- | --- | --- |
| 1 · B0 | One language model receives a fixed evidence excerpt. | Can it produce a valid report with defensible citations? |
| 2 · B1 | Add retrieval-augmented generation (RAG) over reviewed documentation. | Does policy knowledge improve interpretation of the same observations? |
| 3 · B2 | A Python workflow collects additional evidence in a fixed order. | Which findings become possible with broader evidence? |
| 4 · B3 | The model chooses the next diagnostic read or finishes. | Does adaptive selection improve support or save reads compared with B2? |

## Start here

Follow the [environment setup](../README.md#set-up-on-macos-or-linux). Check that the local evaluator bundle exists before using the Redis cases. A fresh clone omits it.

```sh
uv sync --locked --all-groups
test -r datasets/private/milestone-1.yaml && test -r datasets/private/SHA256SUMS && echo "Evaluator inputs present"
.venv/bin/pre-commit run --all-files
```

Expect the presence message and passing or skipped hooks. If the message is missing, obtain the reviewed bundle. Use small synthetic records for unit tests while waiting. File presence alone cannot authorize a replay.

**First regression check** — Ask for service state in the restricted case and expect `unavailable` with zero records. Repeat after opening and closing the full case. This catches accidental reuse of another investigation's evidence.

The commands below describe work to implement. Update the README as each entry point becomes available. Follow the [proposed Python layout](03-repository-structure.md) and keep the evaluator separate from the investigation process.

## Phase 1 · B0 · LLM only

Deliver one scored report from a fixed input. Build the minimum evaluator and replay path inside this phase. The model receives no diagnostic tools or retrieved sections.

### 1A · Verify and replay evidence offline

**Implemented.** Run the [reviewed replay suite](../README.md#verify-replay-and-the-fixed-baseline-offline) before using these views. The suite checks exact section delivery and citation scope. B1 measures ranking quality.

| Check | Where to verify it |
| --- | --- |
| Approved inputs, private references, shared captures and corpus | [Evaluator](../evaluations/replay.py) and [integrity tests](../tests/test_integrity.py) |
| All six sources, historical controls, HTTP projection and case isolation | [Redis replay tests](../tests/test_redis_replay.py) |
| Precision, byte limits, pagination and failed requests | [Reader tests](../tests/test_reader.py) |

Run the evaluator in a trusted local process. Expose only the case and read results through the eventual host interface. The in-process adapter assumes trusted Python callers. A separate restricted server process belongs to B2. Manual review of causal claims starts after reports exist.

1. Build strict public case, manifest, record and private evaluation schemas. Reject duplicate YAML keys. Implement the evaluator's [selection checks](04-incident-yaml-contracts.md#milestone-1-input-selection) before calling a provider.
2. Verify the pinned checksum inventory, selected case files, lineage, splits and knowledge digests. Reject altered files and unauthorized paths. Never fall back to scanning directories.
3. Implement one case-bound reader over the six declared sources. Preserve timestamp precision, including nanoseconds. Apply [replay bounds](02-agent-architecture.md#redis-replay-bounds) before returning data. Test both byte and record limits.
4. Distinguish `unavailable`, `no_matches` and read errors. Track partial coverage independently. Run the [replay checklist](06-evaluation-and-plan.md#milestone-1-replay-checks) offline. Defer knowledge ranking tests to B1.

**Pass when** the offline suite exercises restricted → full → restricted and healthy with fresh sessions. Require exact record counts, correct time filtering and isolation. Block model calls on integrity failures.

### 1B · Freeze the input and report

**Implemented offline.** [Generate the fixtures](../README.md#inspect-the-fixed-input) and run the [baseline tests](../tests/test_baseline.py) before inference. The [sampler](../evaluations/baseline.py) reads only access and backend logs. It follows continuations before sampling. The byte limit includes the public report and omission counts. Drop whole records from the end when space runs out.

| Development view | HTTP statuses in the excerpt | What to verify |
| --- | --- | --- |
| Restricted and full | 204 → 503 → 204 | The excerpt bytes and digest match. Keep a separate run trace for each view. |
| Healthy | 503 → 204 → 204 | The first lookup and backend excerpts are historical. Check the reported refresh interval. |

The [report contract](../src/incident_agent/report.py) accepts a failed operation with an unresolved diagnosis. Put runtime references in evidence ID lists. Pass the original reply bytes to the fixture's report parser. It checks the report against the delivery trace. The sampler reads additional records to choose the excerpt. Those records cannot support a citation.

**Review boundary** — Valid citations establish visibility. Reviewers still need to decide whether each observation supports its claim. The two outage views are a paired control. Service observations become available through diagnostic reads in B2.

- Use the public symptom, incident window and correlation fields. Freeze one route for this experiment, `/api/v1/collection/import-sessions/active`. Record this task-specific assumption when comparing results.
- Across the full case window, order matching access records by observation time and local ID. Take the first, the first change in HTTP status and the last. Remove duplicates. Add the first four backend excerpts. Preserve historical markers and record omissions under a 4 KiB total limit.
- Check the resulting timeline before inference. The failure views should show 204 → 503 → 204. The healthy view starts with a historical 503. Keep the precise refresh interval from the user's report visible.
- Keep the exact sanitized excerpt and its digest in a local evaluator fixture. Compare the shared application observations across full and restricted views. Exclude case names, private IDs, paths, expected outcomes and service state from the prompt.
- Implement the [report schema](02-agent-architecture.md#6-report-contract-draft) in Pydantic. Require citations for observations, supported causes and impacts. Track operation outcome separately from diagnostic certainty.

**Example** — A 503 supports a failed request. A report citing an unseen service stop fails citation validation. A report citing the 503 as proof of a stop fails support review.

### 1C · Run one model and score it

**Offline checks complete. Hosted evidence pending.** The [runner](../evaluations/runner.py) and [offline instructions](../README.md#run-the-b0-baseline-offline) cover one case or all three approved views. Keep a reviewed hosted result for each case before reporting model quality. A scripted response tests the harness only.

#### Checks before adding retrieval

- Compare the payload digest in the run ledger against the fixed input. The ledger includes only the evidence selected for this run and IDs of dropped records.
- Inspect failures and the original validation outcome in the event log. One fresh repair may follow a schema error. The runner never resubmits a malformed reply. Citation scope violations, refusals and transport failures stop immediately.
- Inspect both status fields in the private score. Full-case diagnosis agreement measures agreement with the reviewed label. Missing evidence can make a less specific answer appropriate. Manually review entailment, unsupported specificity and alternative evidence paths against the actual excerpt. Leave unreviewed measures null.
- Check the [budget logic](../evaluations/investigate.py) and [Luna adapter](../src/incident_agent/luna.py). The 180-second limit covers both calls together. The adapter disables SDK retries, hosted storage and tools. Each repair uses the same frozen input.

The runner estimates the input allowance using UTF-8 bytes for the excerpt, instructions and schema plus a framing margin. It reserves the output ceiling before dispatch. It accounts for reported tokens at the [pinned short-context rates](09-technology-stack.md#model-comparison). Treat this as a local spend estimate. Provider billing can differ. Missing usage blocks further hosted requests in that command.

1. Give the provider adapter a request, output schema, deadline and token limit. Return a parsed report or typed error with usage, model ID and latency. Start with a scripted provider for offline tests.
2. Implement the evaluator runner and OpenAI Responses adapter for Luna. Use a single report request by default. Disable implicit retries and permit one bounded schema repair. Record the original failure.
3. Test missing credentials, timeouts, rate limits, malformed output, fabricated references and instructions embedded in logs. Fail closed on unauthorized data. Keep provider errors distinct from evidence-based abstentions.
4. Verify citations against the exact records shown. Score with the [rubric](06-evaluation-and-plan.md#2-evaluation-rubric) after the investigation ends. Review claim support manually. Give credit for uncertainty when the excerpt omits decisive evidence.

**First run** — Implement this interface for a single development case before adding batch execution.

```sh
uv run --no-sync python -m evaluations.runner --split development --case case_0002 --config b0 --provider fake
```

Expect one validated fixture report, a visible-evidence ledger, a score record and zero provider spend. Exclude fake runs from model comparisons. Then repeat with the hosted adapter after checking the API budget and sanitized payload.

**Pass when** offline tests reject invalid citations and cross-case reads. Save a reviewed Luna attempt for each approved case, including failures. Replaying the same input must reproduce the evidence digest. Model wording may vary.

## Phase 2 · B1 · RAG plus fixed context

Reuse the B0 excerpt byte for byte. Add a separate knowledge block. Reserve space for this block before starting paired runs so retrieval never displaces runtime evidence.

1. Have the evaluator export only approved H2 sections from the nine verified documents. Preserve the document revision, digest and source references. Rebuild the index when the approved corpus changes.
2. Index headings and bodies with SQLite FTS5. Build a query from escaped terms in the public symptom and excerpt. Start with BM25, three sections and a stable section-ID tie break. Clear query results between cases.
3. Test retrieval independently. Record ranks for the route contract and both limiter policies across the reviewed queries. Inspect irrelevant hits on the healthy control. If the warning dominates, test a separate route query before introducing embeddings.
4. Cite knowledge as `document_id#section-key`. Check that the cited text was delivered. Keep policy references separate from runtime evidence. On zero matches, preserve the excerpt and record the miss. Flag index failures separately.

**Pass when** a repeated query returns the same ordered IDs, unapproved inputs fail validation and B0/B1 evidence digests match. Compare supported claims, false diagnoses, added tokens and latency per case. Save one example where retrieval helped, hurt or made no difference.

## Phase 3 · B2 · Deterministic diagnostic workflow

Keep the B1 starting evidence and retrieved sections. Freeze both for B3. The host chooses every read. The model writes the report after collection. Determinism applies to collection, since generation can vary.

Expose the tested replay reader through a read-only Model Context Protocol (MCP) server over stdio. Bind the server to one case before discovery. Use a minimal environment and a scoped data directory. Verify that direct and MCP reads return the same records and coverage.

| Order | Read over the incident window | Question |
| --- | --- | --- |
| 1 | search_logs on access logs | Which requests succeeded or failed? |
| 2 | get_http_exchanges | What did the client receive? |
| 3 | search_logs on backend logs | What happened inside the application? |
| 4 | get_service_state | Which runtime events can establish a cause? |
| 5 | search_logs on service logs | What corroborates the service timeline? |
| 6 | get_config with approved fields | When were the settings observed? |

Filter access logs to the selected route. Start with one page per read. Keep continuation and coverage metadata. Deduplicate by case-local evidence ID. Log every read even when its result adds nothing. Preserve observations omitted by the context limit in the evaluator ledger, outside the model's citation set.

**Pass when** repeated runs produce identical ordered reads and evidence digests. Test malformed filters, cursor reuse, unavailable sources and a disconnected server. Confirm that the six-page schedule reaches the decisive records. If it misses them, revise the schedule or budget before comparing B2 and B3.

## Phase 4 · B3 · Agentic investigation

Replace the fixed sequence with a LangGraph loop. Reuse B2's tool schemas, server, initial retrieval, context builder, report prompt and validator.

1. Start each run with empty history. Track visible IDs, completed queries, unresolved questions, remaining budget and stop reason.
2. Ask for one typed read or a finish decision. Validate the action before dispatch. Reject arbitrary paths, case switches and unknown tool names. Count failed attempts against limits.
3. Merge new evidence, update coverage and check progress. Stop when the model finishes, no useful action remains, or the host reaches a limit. Reserve a final call when feasible. Record a failed run if no valid report can be produced.
4. Test the loop with scripted decisions before live inference. Exercise a repeated query, an unavailable source, malicious log instructions, premature completion and budget exhaustion.

**Pass when** every scripted run terminates within bounds and no denied read reaches the adapter. Compare B2 and B3 case by case. Inspect the first divergent read and its effect on the final claim. Keep the fixed workflow if adaptive selection adds cost without improving support.

## Review every phase

Use the [technology plan](09-technology-stack.md) as the starting configuration. Treat model quality as an experimental result. Enforce input integrity, isolation and budgets before accepting any score.

- **Before a run** pin the code revision, input and corpus digests, provider, model, prompt, schema, retrieval settings and limits. Allow zero tool reads for B0/B1 and six for B2/B3. Exclude the shared starting excerpt from this count. Cap each investigation at eight model calls and 180 seconds. Count retries and reserve finalization. Require explicit token and spend ceilings for hosted runs.
- **During a run** write sanitized JSONL events under a fresh directory in ignored `runs/`. Record elapsed time, tokens, read outcomes, IDs shown, truncation, errors and stop reason. Keep private scoring data separate. Use local MLflow when comparing traces becomes useful.
- **After a run** report attempts, failures, valid reports, citation validity, claim support, abstentions, false positives, latency and cost. Mark unavailable metrics explicitly. Review outcomes against the [evidence limits](08-milestone-1-readiness-review.md). Never use evaluator expectations in prompts.
- **Before moving on** compare paired runs on all three views. Repeat three times if budget permits. Record the question, configuration change, observed result, limitation and next decision. Rerun affected baselines after shared contract changes.

| Review case | What to look for when evidence is visible |
| --- | --- |
| Restricted | Explain the failed check and resolution error. Leave the underlying reason open. |
| Full | Connect service lifecycle evidence to the failure and later recovery. |
| Healthy | Separate historical errors from the successful refresh. |

These cases share one development group. Use new independent captures for held-out evaluation. If the private bundle is missing, block benchmark scoring and continue with synthetic contract tests.

## When the plan changes

Finish a small comparison before adding another variable. If time runs short, preserve B0/B1 and publish the limits of that comparison. Resume with B2 when ready.

Try local Gemma on the same fixed excerpt once B0 works. Validate its output schema and context fit first. Defer dense retrieval, larger hosted models, live tools and extra incident families until a recorded failure motivates them.

Update this plan, the [evaluation roadmap](06-evaluation-and-plan.md#5-implementation-order) and the README when a decision changes. Keep previous run records tied to their original versions.
