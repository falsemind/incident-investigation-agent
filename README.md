# Incident Investigation Agent

This project explores how an AI assistant can investigate a software incident using captured evidence and service documentation. The first investigation replays a Redis incident from Vinyl Listen. The goal is to explain what happened, cite the records behind each claim and identify what further evidence would resolve any uncertainty.

**Current status** — The development environment, incident contracts and Redis development set are ready. The next step is a read-only replay adapter. The investigation CLI and automated test suite are still planned.

## Set up on macOS or Linux

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). From the repository root, run the following commands. The first creates `.venv` with Python 3.12 and installs all groups from [uv.lock](uv.lock). The second registers the Git hook for this clone.

```sh
uv sync --locked --all-groups
.venv/bin/pre-commit install
.venv/bin/pre-commit run --all-files
```

To activate the environment in your shell, run `source .venv/bin/activate`. Select `.venv/bin/python` as the project interpreter in your IDE. Setup and offline checks require no model downloads, credentials or running Vinyl Listen services.

### Dependency groups

| Group | What it provides |
| --- | --- |
| Core | OpenAI SDK, MCP Python SDK, Pydantic v2 and PyYAML for inference, read-only tools and input validation |
| `dev` (default) | pytest, Hypothesis, Ruff, mypy, PyYAML type stubs and pre-commit |
| `agent` | LangGraph for the adaptive investigation loop |
| `local` | Ollama Python client and NumPy for local inference and retrieval experiments |
| `tracking` | MLflow 3 for local traces and experiment comparisons |

For core and development tools only, run `uv sync --locked`. Use `uv sync --locked --all-groups` to restore every group. A plain sync removes unselected optional groups. Use the executables in `.venv/bin/` or `uv run --no-sync` to preserve the installed selection.

## Development checks

The [pre-commit hooks](.pre-commit-config.yaml) use the project's virtual environment. They check lock consistency, YAML, TOML, JSON, merge markers and private keys. Python changes also run Ruff lint, formatting checks and strict mypy. Ruff enforces a 120-character line limit with [E501](https://docs.astral.sh/ruff/rules/line-too-long/), with exceptions for cases such as long URLs. Keep `uv` on Git's PATH. Run the following after changing dependencies or before opening a pull request.

```sh
uv lock --check
uv pip check
.venv/bin/pre-commit run --all-files
```

Update [pyproject.toml](pyproject.toml) and regenerate `uv.lock` with `uv lock` when changing dependencies. Commit both files together. Run `.venv/bin/pytest` once the replay tests land.

## How an investigation will work

1. The evaluator verifies the reviewed inputs and binds a fresh session to one public case. The agent receives the incident description and a bounded evidence excerpt.
2. Retrieval selects approved sections from the Vinyl Listen knowledge base. Start with SQLite FTS5 and compare it with local embeddings later.
3. A local MCP server exposes four read-only operations over stdio. The host limits the time window, response size and number of calls. The agent can search logs and inspect HTTP exchanges, service state and configuration.
4. The host validates the structured report and checks citations against records returned during the run. The evaluator separately scores whether those records support the diagnosis.

The first experiment compares a fixed excerpt, retrieval, a fixed tool sequence and adaptive tool selection. The full, restricted and healthy Redis cases share one development group. The restricted view tests whether the agent leaves the cause open when service evidence is missing. See the [evaluation plan](docs/06-evaluation-and-plan.md) for acceptance checks.

## Models and local tracing

- **Hosted inference** uses GPT-6 Luna through the Responses API. Set `OPENAI_API_KEY` in the shell running hosted experiments and verify API billing first. Send only approved public evidence. A local trace store still allows hosted inference to receive the prompt.
- **Local inference** uses a separately installed [Ollama server](https://ollama.com/download) on loopback. Start with Gemma 4 E4B at 4-bit and benchmark 12B at 8-bit if memory permits. The [technology plan](docs/09-technology-stack.md) lists model tags, budgets and comparison criteria.
- **Local observability** uses sanitized events under `runs/`. For the optional MLflow UI, run `MLFLOW_DISABLE_TELEMETRY=true .venv/bin/mlflow server --host 127.0.0.1 --port 5000` from the repository root. Open [the local dashboard](http://127.0.0.1:5000). Set `MLFLOW_TRACKING_URI=http://127.0.0.1:5000` and `MLFLOW_DISABLE_TELEMETRY=true` in the client shell. Leave LangSmith tracing disabled for local-only runs.

## Evidence and repository layout

| Location | Use |
| --- | --- |
| [datasets/public/cases/](datasets/public/cases/) | Sanitized replay inputs. Only the selected case is visible to an investigation. |
| [knowledge_base/vinyl_listen/](knowledge_base/vinyl_listen/) | Nine reviewed documents. Retrieve only the sections approved by the knowledge manifest. |
| `datasets/private/` | Local evaluator inventory, splits, provenance and labels. Obtain the reviewed bundle separately for scoring a fresh clone. |
| [docs/](docs/) | Design, case authoring, review and evaluation material. Keep these files out of retrieval. |
| `runs/` | Local reports, traces and metrics. Excluded from Git. |

Follow the [input selection contract](docs/04-incident-yaml-contracts.md#milestone-1-input-selection) and [readiness review](docs/08-milestone-1-readiness-review.md) before scoring. Verify the pinned digest and inventory before exposing evidence. Keep private labels, other cases and credentials out of model context, tool results and traces.

## Project guides

- [Overview and scope](docs/00-project-overview.md) · [Incident catalog](docs/01-incident-catalog.md)
- [Agent architecture](docs/02-agent-architecture.md) · [Planned repository structure](docs/03-repository-structure.md)
- [Evidence capture](docs/05-evidence-and-capture.md) · [Vinyl Listen source validation](docs/07-vinyl-listen-source-validation.md)
