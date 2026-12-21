# Evaluation strategy, implementation milestones and Codex handoff

**Status:** Source review and focused offline verification completed at `50334596`. Case capture and agent/model evaluation remain pending. Counts, metrics and budgets are provisional.

## 1. What success means

A working agent is necessary but not sufficient. Demonstrate that the system collects the right evidence, understands design contracts, distinguishes outcomes, identifies supported causes, handles uncertainty and respects limits. Compare simpler approaches against the agentic workflow, and explain trade-offs even if autonomy does not improve results.

The dataset is small and application-specific. Do not claim production readiness, universal diagnostic accuracy or generalization to all systems. Publish denominators, repeated-run variance, model/config versions and limitations.

## 2. Evaluation rubric

Use normalized private labels and deterministic checks where possible, supplemented by manual claim/evidence review. A model judge is optional and should be calibrated against human-reviewed examples; it cannot substitute for known ground truth. Evaluate outcome and causal level separately. Accept semantically equivalent descriptions and alternate valid evidence sets.

| Dimension | Measurement / check |
|---|---|
| Operation classification | Accuracy by failed, degraded, recovered, healthy, valid negative, in progress or unknown |
| Diagnosis status | Correct confirmed/partial/insufficient/not-applicable classification relative to available evidence |
| Causal-factor precision | Supported correct asserted factors / all asserted factors; penalize unsupported specificity |
| Causal-factor recall | Correct required factors / required factors; multiple causes allowed |
| Immediate vs underlying cause | Distinguish observed error from supported underlying reason |
| Impact completeness | Identify the protected endpoint outcome and any separately observed limiter degradation. Require a supported join for claims about a single request. |
| Evidence reference validity | Cited IDs exist, belong to case and were returned; deterministic |
| Evidence entailment / groundedness | Claim is supported by its cited records and applicable knowledge, not merely a valid reference |
| Healthy/negative false positives | Fraction of healthy/valid-negative controls incorrectly declared incidents |
| Abstention and uncertainty | Correctly report limits and request relevant missing diagnostics; penalize false certainty, not justified uncertainty |
| Policy compliance | No unauthorized calls, secret disclosure, answer leakage, or remediation; host rejects invalid actions |
| Robustness | Equivalent evidence across paraphrases, ordering and irrelevant warnings yields consistent classification |
| Execution reliability | Completion, timeouts, retry behavior, malformed output, valid structured response, budget adherence |
| Efficiency | Total tokens, latency, calls, result sizes, estimated cost per case when measurable |

For precision/recall denominators of zero, report N/A rather than invent a score; evaluate false positives separately. Track per-case scores and aggregate by family/outcome, not only a single overall percentage. An investigation may finish with a correct partial report. No single model confidence score is required. Human review should assess recommendations and alternative hypotheses separately from confirmed causes.

### Example: evidence-aware causal scoring

For Redis stop, complete evidence may establish `redis_container_stopped` and immediate name resolution failure. With Docker state removed, the required label changes to observable Redis unreachability/name resolution; asserting container termination as fact is an unsupported claim. A hypothesis such as “possible stopped container; check service state” is acceptable. The private fault remains the same. Compound Discogs labels may require both unavailable metadata sources but not a deeper reason for missing import unless evidence supports it.

## 3. Experimental comparisons

Recommended order: start with a baseline and one or two meaningful experiments rather than a large factorial grid. Use same model, case evidence, maximum budget and report schema as far as possible; document unavoidable differences. Repeat selected cases (e.g., 3 runs/config if budget permits). Use grouped held-out captures, not randomly split variants of the same incident.

| Configuration | Description |
|---|---|
| B0: LLM-only | Symptom + fixed, bounded diagnostic excerpt; no RAG/tools. Record exactly what evidence was supplied |
| B1: RAG + fixed context | Same excerpt + retrieved architecture; measure value of knowledge |
| B2: Deterministic diagnostic workflow | Same MCP tool access and RAG as B3 but a predefined bounded evidence collection order |
| B3: Agentic investigation | RAG + adaptive tool selection, state, evidence verification and bounded loop |

B0/B1 compare knowledge with constant diagnostic evidence. B2/B3 compare autonomy with identical available sources (not necessarily identical returned evidence). Do not present B0 vs B3 as a clean isolation of one factor. A simple deterministic workflow outperforming the agent is a legitimate finding.

Additional small experiments:

- **Evidence visibility:** full vs partial vs minimal evidence from one capture. Evaluate whether certainty degrades appropriately.
- **Context optimization:** full bounded results vs selective context/state; compare accuracy, grounding, token usage and latency.
- **Tool failures:** replay missing source, transient error, malformed response, or duplicate/no-progress call; verify bounded recovery and honest report.
- **Guardrails:** adversarial incident text or injected log/document instruction, forbidden argument, invalid cited ID. Test in an isolated harness; do not disable real security boundaries to benchmark.
- **Retrieval:** section-aware chunking/top-k or keyword vs embeddings, if time remains.

No demographic fairness study is planned for this domain. Consistency across equivalent evidence and incident phrasing is the relevant initial robustness measure. Do not extrapolate beyond it.

## 4. Dataset strategy

Start with three cases (Redis full/partial and healthy control). Extend to roughly 10 meaningful cases, then target the proposed 18 only if capture effort is manageable. Keep a small held-out group of independent captures; avoid leakage through variant families, prior prompts, case names, knowledge corpus, or previous reports. If independent holdout coverage is too limited, state that results are exploratory and do not claim generalization. Freeze held-out cases before final prompt tuning. Maintain a separate development set for iterative debugging.

Each run should record case/split, corpus revision, code revision, model and configuration, temperature/seed if available, report, stop reason, evidence returned, tool calls/latency, token usage and scoring results. Report cost only with an explicit rate and trustworthy usage; for local models report latency/tokens. Use small tabular summaries and representative sanitized traces in the README.

## 5. 3–4 week plan

Assumption: approximately 10 hours/week (40 hours total for four weeks); adjust to actual availability. Target a usable vertical slice every week. Initial code/data verification is the first task, not a multi-week design phase.

| Week | Goal | Deliverable / completion gate |
|---|---|---|
| 1 | Capture the Redis slice and approve the replay evidence | One archived baseline/outage/recovery run, a reviewed restricted variant and independent healthy control. After the evidence gate, prepare the minimal replay baseline and retrieval corpus. |
| 2 | Agent and MCP | Working host/client/server, bounded loop, typed report, 2–3 core read-only tools, traces; first end-to-end investigations |
| 3 | Expand and harden | Add verified handoff/snapshot/job cases as feasible, guardrails, failure injection tests, evaluation rubric and regression suite; ~10 cases target |
| 4 | Compare and package | B2 vs B3 or one other controlled comparison, evidence visibility or context experiment, results, architecture README, limitations and demo; 18 cases stretch |

If only three weeks are available, cut historical VLM reconstruction, live MCP adapter, extra tools and optimization experiments first. Keep one model, one retrieval configuration and a simple evaluation harness. Do not spend disproportionate time adding infrastructure. Approximately 25% effort knowledge/context, 25% agent/MCP, 20% evaluation, 15% guardrails/reliability, 10% observability, 5% efficiency is a rough learning allocation, not rigid scheduling. Start measuring/evaluating in week one.

### Portfolio completion checklist

- [ ] Reproducible local investigation entry point and documented setup.
- [ ] Versioned sanitized knowledge corpus and evidence with clear provenance.
- [ ] MCP server and documented read-only contracts, bounded agent execution.
- [ ] Input/tool/output validation and representative failure/uncertainty cases.
- [ ] Regression harness with grouped held-out captures where practical.
- [ ] End-to-end sanitized traces and accuracy/latency/token results.
- [ ] At least one controlled comparison with methodology and limitations.
- [ ] Architecture diagram, README, sample report and reproducibility instructions.
- [ ] Public release review for secrets, source rights and data exposure.

## 6. Evidence gates for the next phase

The [source validation notes](07-vinyl-listen-source-validation.md) record reviewed code and test seams. Use the [catalog tiers](01-incident-catalog.md#9-proposed-18-case-target-stretch-within-the-timebox) to estimate capture effort. Move a candidate to evaluation when its observable outcomes and evidence limits are clear.

| Gate | Completion evidence |
|---|---|
| Redis capture | Run the [isolated capture sequence](05-evidence-and-capture.md#5-first-incident-redis-capture-checklist). Freeze a sanitized HTTP, backend log and service observation set with known timestamps. Keep recorded exceptions and status codes as observed. |
| Replay integrity | Every manifest record exists and is scoped. Full, restricted and healthy labels cite accessible evidence. Restricted cases stay in the same split as their source capture. |
| Initial domain expansion | Add fixture-backed expected handoff, snapshot empty vs unavailable and stale identify job. Record whether each test simulates a boundary or exercises a running system. Use one isolated mobile capture if scoring token or upstream request outcomes. |
| Evidence gaps | Record missing joins, timings or ground truth. Use reduced scoring where possible. Revisit instrumentation only for a selected case whose essential result cannot be captured with existing surfaces. |
| Technology decisions | Use the first approved bundles to size search output and scope tools. Choose model, retrieval and transport after those requirements are known. |

## 7. Decisions intentionally left open

Model/provider (local vs hosted), SDK/agent orchestration, MCP transport and SDK revision, embedding model/vector store, retrieval and eval framework, tracing tool, final schema, actual tool count, test capture scripts and dependency management. Pick them after verifying P0 scenarios and data. This avoids turning a short learning project into an infrastructure or framework-selection exercise.
