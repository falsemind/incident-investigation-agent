# Technology choices for Redis replay

**Proposed decision.** Start with a Python CLI, GPT-6 Luna, a read-only replay adapter and deterministic scoring. Use the same investigation contract for local Gemma runs. The [readiness review](08-milestone-1-readiness-review.md) covers the inputs. Model performance and memory fit still need measurement.

## Runtime

| Area | Choice | Reason |
|---|---|---|
| Project | Python 3.12, uv, pyproject.toml and a committed uv.lock | Reproduce the CLI and evaluator in one environment. Use optional dependency groups for experiments. |
| Inputs | PyYAML safe loading with duplicate-key rejection, Pydantic v2 strict schemas, standard library JSON and SHA-256 | Validate reviewed inputs, tool arguments, decisions and reports. Preserve capture precision and distinguish missing values from nulls. |
| Host | Plain Python for fixed workflows, [LangGraph StateGraph](https://docs.langchain.com/oss/python/langgraph/overview) for adaptive investigation | Share retrieval, tool dispatch, budgets and validation. Keep transitions visible and testable. Use in-memory state per run. |
| Inference | Official OpenAI Python SDK with Responses API, Ollama Python client on loopback | One provider adapter per backend. LangChain model integrations are optional if a later experiment needs them. |
| Diagnostics | Official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), FastMCP server over stdio | Start a local child process per investigation with a fixed case and minimal environment. Exercise discovery and serialization without a network listener. |
| Retrieval | Markdown H2 sections, SQLite FTS5 with BM25 ranking, then local [EmbeddingGemma](https://ollama.com/library/embeddinggemma) through Ollama and NumPy cosine search | Compare exact error and configuration terms with paraphrased queries. A flat matrix suffices for nine documents. |
| Observability | Local JSONL events and reports under ignored runs/, optional MLflow 3 UI with SQLite | Run offline and compare experiments without a hosted account. |
| Quality | pytest, Hypothesis for boundary cases, Ruff, mypy, uv lock checks | Run replay, scoring and provider fixture tests offline in CI. Keep paid and hardware benchmarks explicit. |

The first slice needs only the CLI, contracts, replay, tests and one model adapter. Add the graph when the model starts choosing actions. Run the CLI directly on macOS and reuse the frozen captures. A web service, queue and container platform can wait for live investigations.

## Model comparison

| Role | Model ID or Ollama tag | Starting point |
|---|---|---|
| Hosted baseline | `gpt-6-luna` | Standard short-context input $0.10 and output $0.50 per million tokens. Use the [Responses API](https://developers.openai.com/api/docs/models/gpt-6-luna/) with a constrained action schema. |
| Local baseline | `gemma4:e4b-it-q4_K_M` | 6.6 GB download. Test report validity and tool selection first. |
| Larger local model | `gemma4:12b-it-q8_0` | 13 GB download. Try after measuring E4B. Use `gemma4:12b-it-q4_K_M` (8 GB) if memory pressure or swapping interferes. |
| Hosted comparison | `gpt-6.1-terra` | Standard short-context input $1 and output $5 per million tokens. Retest ambiguous cases where Luna had sufficient evidence and still failed. |

Check [OpenAI model IDs](https://developers.openai.com/api/docs/models/), [rates](https://developers.openai.com/api/docs/pricing/) and [Ollama tags](https://ollama.com/library/gemma4/tags) when benchmarking. A run totaling 20,000 uncached input and 2,000 billable output tokens across all calls costs about $0.003 on Luna or $0.03 on Terra at these rates. Record actual usage including retries and reasoning. Check the API project's balance before the first paid run. [ChatGPT credits](https://help.openai.com/en/articles/12642688-using-credits-for-flexible-usage-in-chatgpt-free-go-plus-pro-sora) and [API billing](https://help.openai.com/en/articles/9039756-billing-settings-in-chatgpt-vs-platform) are separate.

On the M4 Pro with 24 GiB unified memory, run one generator at a time, one request at a time. Start with an explicit [8,192-token context](https://docs.ollama.com/context-length), reserve room for output and test 16,384 if necessary. Measure peak memory, swap growth, cold load and warm latency. Download size excludes runtime overhead and the context cache. Precompute embeddings before loading the generator. Keep the same evidence budget across models and log truncation or overflow. Never silently switch a local run to a hosted model.

## Investigation and guardrails

1. The evaluator verifies the [approved inventory](04-incident-yaml-contracts.md#milestone-1-input-selection), binds one case and starts a fresh session. Give the server only approved case data. Keep private labels, manifests containing evaluation answers, review notes and sibling cases outside the model's reach. Send only reviewed public context to hosted inference.
2. Retrieve approved sections by ID. Start with the same bounded excerpt for every model. Index only manifest-approved H2s and invalidate the index on digest changes. For long sections, embed smaller passages and map hits back to their parent section. Check retrieval of both quota policies and the route contract before tuning top-k.
3. Have the model propose one read or a final report per turn. Use a common JSON schema supported by both adapters, with [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) locally. Validate again in Python. Record malformed actions separately from transport failures. Test native tool calling as a separate variable.
4. The host checks the tool allowlist, remaining budget and progress. The server independently enforces the [read bounds](02-agent-architecture.md#redis-replay-bounds) for search_logs, get_http_exchanges, get_service_state and get_config. Cap each page at 10 records and 8 KiB. Treat tool text as data. Only the host can dispatch a call.
5. Start with six reads, eight inference calls including one reserved finalization call, one schema correction within that limit, and a 180-second wall-clock limit. Set token and spend ceilings before each benchmark. Stop on repeated unproductive actions. Return a partial result with an explicit reason when limits prevent completion.
6. Verify every citation against evidence and knowledge actually returned in this run. Reject invented references. Review whether the evidence supports each claim separately. Preserve uncertainty when service observations are unavailable.

Use Pydantic and policy functions for these checks. [Guardrails AI](https://github.com/guardrails-ai/guardrails) is installable as guardrails-ai. Introduce a specific validator only after a measured failure justifies its dependencies, inference costs and data handling.

## Tracing and evaluation

Use a single event writer for both providers. Record opaque run IDs, input and corpus digests, model version or digest, prompt version, settings, step timings, tool name, result size, returned IDs, validation codes, usage, cost and stop reason. Keep prompts, raw logs, private labels and model reasoning out of traces. Store the sanitized report separately. Missing usage is unknown. Track local latency and memory separately from API spend.

Use [manual MLflow spans](https://mlflow.org/docs/latest/genai/tracing/app-instrumentation/manual-tracing/) with allowlisted attributes and a [loopback tracking server](https://mlflow.org/docs/latest/self-hosting/architecture/tracking-server/). Log evaluator metrics after the investigation finishes. Keep scoring callable without MLflow. Inspect one exported trace for unintended payloads before running the suite.

[LangSmith can trace Ollama](https://docs.langchain.com/langsmith/trace-with-langchain). Its [hosted setup](https://docs.langchain.com/langsmith/observability-quickstart) requires an account and API key, and [self-hosting](https://docs.langchain.com/langsmith/platform-setup) requires Enterprise. Choose MLflow for local control. Revisit LangSmith if hosted trace sharing and annotation become priorities.

## First experiment

1. Pass the [replay checks](06-evaluation-and-plan.md#milestone-1-replay-checks) without a model. Exercise full, restricted and healthy cases, including restricted immediately after full. Block scoring on any isolation or integrity failure.
2. Run Luna on B0 (fixed excerpt), B1 (add lexical retrieval), B2 (fixed read order) and B3 (adaptive reads). Compare B2 and B3 with the same tools, retrieval and budgets. Measure whether adaptive reads improve evidence coverage or reduce cost.
3. Run both local models on B2 and B3 with identical public inputs. Repeat three times per case and configuration if practical. Report first-pass schema success, valid citations, supported causal claims, correct abstentions, false positives on healthy evidence, latency and cost per accepted report. Track failures in the denominator.
4. Inspect the first failing step. Test dense retrieval for missed sections and Terra for reasoning errors with adequate evidence. Promote a more expensive option only when the improvement repeats on independent captures. The three Redis variants share one development group. Apply the [evaluation rubric](06-evaluation-and-plan.md) before claiming a quality gain.
