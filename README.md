# VendorLens

Review supplier risks from source documents, check the evidence, and keep approval in human hands.

[![CI](https://github.com/prkhunti/VendorLens-Next/actions/workflows/ci.yaml/badge.svg)](https://github.com/prkhunti/VendorLens-Next/actions/workflows/ci.yaml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](infra/docker-compose.yaml)
[![AWS CDK](https://img.shields.io/badge/AWS-CDK-FF9900?logo=amazonwebservices&logoColor=white)](infra/iac)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

VendorLens builds on [multi-agent-system](https://github.com/prkhunti/multi-agent-system)
with a standalone Python SDK and CLI. Start with a synthetic supplier or bring extracted
text from your own documents. The local workflow produces a draft. The optional service
stack adds persistent cases, analyst confirmation and independent approval.

| Goal | Start here | Requirements |
| --- | --- | --- |
| See a review in the terminal | [Run the demo](#quick-start-cli-demo) | Python 3.12+ |
| Run a free local LLM | [Try Qwen](#run-local-qwen) | Ollama and the CLI, or Docker Compose v2 and Make |
| Generate a risk register and inspect quotations | [Review a case](#review-a-local-case) | Installed CLI and JSON |
| Integrate with a Python application | [Use the SDK](docs/local-review.md#python-sdk) | Python 3.12+ |
| Explore the REST API | [Start the API](#quick-start-credential-free-docker-stack) | Docker Compose v2 and Make |
| Test approval and controlled execution | [Run the governed flow](#complete-governed-docker-flow) | Docker Compose v2 and Make |

## Why VendorLens

A contract can contain an unlimited liability clause, while a security questionnaire
can simply leave out independent assurance. Those findings need different follow-up.
VendorLens shows reviewers which statements have a matching quotation and which need
more evidence. An analyst can inspect the draft before any decision reaches an approver.

## Key Features

- **Local drafts** use offline keyword rules by default. Choose a local model through
  Ollama or opt into OpenAI, Amazon Bedrock or a LiteLLM proxy.
- **Evidence checks** match quotes to document titles and source text, record SHA-256
  hashes and recheck the saved draft before exporting Markdown.
- **Specialist reviews** run security, legal and financial checks in parallel through
  LangGraph. A synthesis step produces a typed recommendation.
- **Durable cases** use PostgreSQL for checkpoints and audit events, with pgvector
  for case-scoped search. An interrupted review can resume after a restart.
- **Controlled actions** require a separate approver. The MCP tool accepts an action ID
  and retrieves the approved arguments from storage. The bundled supplier adapter simulates the write.

## Architecture

```mermaid
flowchart TD
    CLI["CLI or Python SDK"] --> Graph["LangGraph review"]
    API["FastAPI case service"] --> Graph
    Graph --> Security["Security"]
    Graph --> Legal["Legal"]
    Graph --> Finance["Finance"]
    Security --> Synthesis["Typed findings and recommendation"]
    Legal --> Synthesis
    Finance --> Synthesis
    Synthesis -->|Local| Draft["Draft report for human review"]
    Synthesis -->|Service| Proposal["Analyst review and action proposal"]
    Proposal --> Outbox["Transactional outbox"]
    Outbox --> Approval["Independent approval"]
    Approval -->|Approved ID| MCP["MCP execution tool"]
    MCP --> Supplier["Simulated supplier system"]
    API <--> DB[("PostgreSQL and pgvector")]
    DB <--> Proposal
```

LangGraph coordinates the reviewers. The service stores evidence, review state,
proposals and receipts in PostgreSQL. The Docker example uses a local approval workflow.
The AWS configuration uses Step Functions for the longer business transaction.

## Supported Providers

| Provider | Credential | Intended use |
| --- | --- | --- |
| Deterministic | None | Offline development, tests, CI, and repeatable demonstrations |
| Ollama | None | Local Qwen or another installed instruction model with JSON schema support |
| OpenAI Responses | `OPENAI_API_KEY`, `OPENAI_MODEL` | Native hosted model generation |
| Amazon Bedrock | AWS credentials | Converse generation and Titan embeddings |
| LiteLLM | Gateway configuration | Isolated logical-model routing through a trusted proxy |

Provider availability is configuration-driven. Live providers are opt-in, and provider fallback
must never weaken a case's data-classification policy.

## Quick Start: CLI Demo

[Download the ZIP](https://github.com/prkhunti/VendorLens-Next/archive/refs/heads/main.zip),
extract it and open a terminal in `VendorLens-Next-main`. Alternatively, clone the repository.

```bash
git clone https://github.com/prkhunti/VendorLens-Next.git
cd VendorLens-Next
```

Use Python 3.12 or newer with `venv` and `pip`. Installation downloads dependencies.
The demo runs offline once installed. Install from this checkout using the trailing
dot in `pip install .`. This project is distributed through GitHub.

**macOS and Linux**

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
vendorlens demo
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\vendorlens.exe demo
```

Use your installed Python version in place of `-3.12` if needed. For the following
commands on Windows, replace `vendorlens` with `.\.venv\Scripts\vendorlens.exe`.

The demo creates no case or report files. Run it as often as you like.

```text
Backend: deterministic
Northstar Analytics (synthetic) | 4 findings
  high     Financial continuity concern [Financial statement]
  high     Unlimited liability clause [Contract]
  medium   Independent security assurance is missing [no evidence]
  critical Shared credentials are permitted [Security questionnaire]
Suggested outcome: escalate
Draft requires human review. No action taken.
```

## Run Local Qwen

Qwen runs on your machine without an API key or per-request charges. Choose either
the CLI for a draft or Docker for the complete approval workflow. The first model
download is about 1 GB. Allow additional space for the runtime and Docker images.
CPU inference can take several minutes.

### CLI draft

After the [CLI setup](#quick-start-cli-demo), install and start [Ollama](https://ollama.com/download).
If the desktop app is already running, skip `ollama serve`. Otherwise run it in a
separate terminal. Then run these commands in your activated Python environment.

```bash
ollama pull qwen2.5:1.5b-instruct
vendorlens demo --provider ollama --model qwen2.5:1.5b-instruct
```

To save a synthetic draft and recheck its citations, use fresh output paths.
Skip `init` if you already have a case.

```bash
vendorlens init
vendorlens review vendorlens-case.json --provider ollama --model qwen2.5:1.5b-instruct --output reports/qwen
vendorlens report reports/qwen/review.json --output reports/checked.md
```

Check the backend and model in the draft. Inspect each quotation against its source
before relying on the finding. To switch models, run `ollama list` and pass another
installed local tag to `--model`. If omitted, the Ollama provider uses `OLLAMA_MODEL`.

### Docker with approval and MCP execution

Use Docker Compose v2 and Make in a fresh checkout with the example settings.
Stop any running VendorLens stack first. This path runs Ollama inside Docker,
so you can skip the host CLI and Ollama installations.

```bash
make qwen-smoke
make qwen-down
```

The first command pulls the selected model if needed, then runs the
[governed flow](#complete-governed-docker-flow) on synthetic documents. It simulates
the analyst and a separate approver, checks literal citations and replays the approved
MCP call to verify that it returns the same receipt. Look for `"model_backend": "ollama"`,
`"status": "ok"` and `"action_status": "executed"`. The supplier system is simulated.
Use `make qwen-up` to start the services without creating a case. The API remains
available at [localhost:8000/docs](http://localhost:8000/docs) until `make qwen-down`.
The model and database volumes persist. Docker uses its own model cache and keeps
Ollama off the host network. Set `OLLAMA_MODEL` in `.env` to change the downloaded tag.

## Review A Local Case

```bash
vendorlens init
vendorlens review vendorlens-case.json --output vendorlens-output
vendorlens report vendorlens-output/review.json --output another-report.md
```

| File | What to inspect |
| --- | --- |
| `vendorlens-case.json` | Synthetic supplier and three documents. Edit this file to review your own extracted text. |
| `vendorlens-output/report.md` | Risk register, missing evidence, matched quotes, suggested remediation and source hashes. |
| `vendorlens-output/review.json` | Full source text and typed draft with status `requires_human_review`. |
| `another-report.md` | Optional export after revalidating the saved draft. |

For example, the security finding quotes “Support uses shared credentials.” The
assurance finding has no quotation. A reviewer needs to request supporting evidence.

Use a new output directory for each run. The CLI refuses to overwrite existing files.
Keep inputs and reports private. Files are unencrypted and can include sensitive text.
The input accepts up to 50 uniquely titled documents, 1 MB of combined text and 4 MB
of JSON. Extract text from PDFs or Word files first. See the [CLI and SDK guide](docs/local-review.md)
for exit codes, validation and limitations.

## Quick Start: Credential-Free Docker Stack

From the extracted or cloned repository, use Docker Desktop or Docker Engine,
Compose v2 with `up --wait`, and Make. On Windows use WSL with Docker integration.
The stack runs independently of the Python installation above.

```bash
make env
make dev-build
```

Wait for the API to start, then open one of these local URLs.

| Service | URL |
| --- | --- |
| API documentation | <http://localhost:8000/docs> |
| API health | <http://localhost:8000/health> |

The API, PostgreSQL, Redis, and outbox worker run in containers. The API uses hot reload while the
source tree is bind-mounted. The default model remains deterministic, so this path makes no live
model or cloud calls. Stop it with `Ctrl+C`, or use `make dev-down` from another terminal.

## Complete Governed Docker Flow

Use the same Docker prerequisites and the default `.env.example` settings. Stop the
development stack with `make dev-down` first if it is running. A single command
builds and starts the services, waits for readiness and runs the synthetic case.

```bash
make smoke
```

The governed profile starts FastAPI, PostgreSQL with pgvector, Redis, the transactional outbox
worker, and the approval-gated MCP server. The smoke verifies migrations, retrieval, durable
pause/resume, review persistence, independent approval, MCP execution, and audit history without
requiring model credentials. Look for `"status": "ok"` and `"action_status": "executed"`
in the final JSON. Execution uses the in-memory supplier adapter. The services stay
up for inspection. Use `make governance-up` to start them without creating a case.

| Service | URL |
| --- | --- |
| API documentation | <http://localhost:8000/docs> |
| API health | <http://localhost:8000/health> |
| MCP endpoint | <http://localhost:8001/mcp> |

Stop the stack while preserving local volumes:

```bash
make governance-down
```

Compose binds published ports to loopback. Development headers are trusted locally.
Keep this configuration on a trusted workstation. Docker publishes PostgreSQL on host port 55432 by default to avoid colliding with a local
PostgreSQL installation. Override it with `POSTGRES_HOST_PORT` if needed. Use `make down-v` only
when you also want to remove local volumes.

Business endpoints require explicit local identity headers when `AUTH_MODE=dev`:

```text
X-Actor-ID: analyst@example.com
X-Tenant-ID: tenant-demo
X-Roles: analyst
```

## Review And Approve A Supplier

Create a case:

```bash
curl -X POST http://localhost:8000/api/v1/cases \
  -H 'content-type: application/json' \
  -H 'X-Actor-ID: analyst@example.com' \
  -H 'X-Tenant-ID: tenant-demo' \
  -H 'X-Roles: analyst' \
  -d '{
    "supplier_name": "Northstar Analytics",
    "description": "Critical analytics processor",
    "documents": [
      {
        "title": "Security questionnaire",
        "content": "Administrators may use shared credentials."
      },
      {
        "title": "Master services agreement",
        "content": "The customer accepts unlimited liability."
      }
    ]
  }'
```

The simple synchronous path is `POST /api/v1/cases/{case_id}/reviews`. To demonstrate a durable
human-in-the-loop execution, start a review with a client idempotency key:

```text
POST /api/v1/cases/{case_id}/review-executions
{
  "idempotency_key": "<uuid>",
  "require_evidence_confirmation": true
}
```

The response contains an opaque `execution_id` and an `awaiting_input` interrupt. The analyst can
inspect it with `GET /api/v1/cases/{case_id}/review-executions/{execution_id}` and resume the same
checkpoint with:

```text
POST /api/v1/cases/{case_id}/review-executions/{execution_id}/resume
{
  "decision": "confirm",
  "comment": "Evidence checked against the source documents."
}
```

Repeating the start request with the same idempotency key or redelivering a terminal resume does
not rerun completed graph nodes or create another persisted review.

After review, POST `/api/v1/cases/{case_id}/actions` with an idempotency UUID. A different
principal carrying the `approver` role must POST a decision to
`/api/v1/actions/{action_id}/decision`. Only then can the MCP
`execute_supplier_decision(action_id)` tool apply the immutable stored arguments.

## Configure Live Providers

The CLI and [Python SDK](docs/local-review.md#python-sdk) default to offline rules even if
`MODEL_BACKEND` is set. Select a provider explicitly on `demo` or `review`. The optional
`--model` overrides the corresponding environment setting for one run.

| `--provider` | Model setting | Example |
| --- | --- | --- |
| `deterministic` | No model | `vendorlens demo` |
| `ollama` | `OLLAMA_MODEL` | `vendorlens demo --provider ollama --model qwen2.5:1.5b-instruct` |
| `openai` | `OPENAI_MODEL` | `vendorlens demo --provider openai` |
| `bedrock` | `BEDROCK_MODEL_ID` | `vendorlens demo --provider bedrock` |
| `litellm` | `MODEL_ALIAS` | `vendorlens demo --provider litellm --model supplier-review` |

For the service stack, run `make env`, select `MODEL_BACKEND` and the matching model in
`.env`, then run `make governance-up`. The API uses the operator's settings for every case.
For bundled Ollama use `make qwen-up`, which sets the internal endpoint automatically.
`/health` reports the configured backend. Run a review to check model availability.

Live requests send case details, document titles and passages, specialist findings and
any analyst confirmation to the selected endpoint across the review. Use a trusted
endpoint and check data-sharing rules and charges first. No automatic provider fallback
occurs. Invalid citations or malformed replies stop the review.

- Ollama defaults to `http://127.0.0.1:11434` on the host. Use local tags only.
  Each serialized user prompt, including metadata, is limited to 6,000 UTF-8 bytes.
  Supply short excerpts for this mode. Larger prompts fail explicitly.

- OpenAI uses `OPENAI_API_KEY` and an `OPENAI_MODEL` available to your account.
- Bedrock requires AWS credentials and `BEDROCK_MODEL_ID` and uses Converse.
- LiteLLM requires a reachable proxy and a configured logical model alias.

The optional proxy runs under the `gateway` Compose profile. Configure
`LITELLM_MASTER_KEY`, `LITELLM_BEDROCK_MODEL` and AWS access before `make gateway-up`.
Point the API container at `http://litellm:4000/v1` via `LITELLM_BASE_URL`, and set
`LITELLM_API_KEY` to a valid proxy key. Recreate the API after configuration changes.

Live-provider promotion requires the evaluation suite to pass for the exact model and prompt
version. Provider fallback is never allowed to weaken a case's data-classification policy.

## Environment Variables

`make env` copies [.env.example](.env.example) only when `.env` is absent.
The template supplies all settings needed by the local stack. Compose overrides
the database and checkpoint settings for its internal network.

| Variable | Required | Purpose |
| --- | --- | --- |
| `MODEL_BACKEND` | No | Service provider, defaults to `deterministic` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Optional | Ollama endpoint and model tag, defaults to `qwen2.5:1.5b-instruct` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | For OpenAI | Server-side credential and model ID |
| `BEDROCK_MODEL_ID` | For Bedrock | Bedrock Converse model identifier |
| `LITELLM_BASE_URL` | For LiteLLM | Trusted gateway endpoint |
| `DATABASE_URL` | For PostgreSQL | SQLAlchemy async database URL |
| `CHECKPOINT_BACKEND` | No | `memory` or `postgres` LangGraph checkpoints |
| `AUTH_MODE` | Yes | Development headers or OIDC token validation |
| `OIDC_ISSUER`, `OIDC_AUDIENCE` | For OIDC | Production identity validation |
| `APPROVAL_WORKFLOW_BACKEND` | Yes | Local approval or Step Functions |
| `EMBEDDING_BACKEND` | Yes | Deterministic or Bedrock embeddings |

Never commit `.env`, API keys, AWS credentials, private endpoints, supplier documents, or
generated review outputs containing sensitive information.

## Development And Quality Checks

In an active Python virtual environment, install the development tools and run the
unit tests without Docker.

```bash
python -m pip install -e ".[dev]"
python -m pytest tests/unit
```

`make test-unit` runs the same tests. For the full suite, use Docker.

```bash
make lint
make typecheck
make test
make iac-test
make down
```

`make test` includes the unit, integration and evaluation suites with PostgreSQL
checkpoint recovery. Use `make test-integration`, `make test-eval`, `make test-checkpoint`
or `make test-mcp` to narrow the run. `make iac-test` runs the CDK assertions and
TypeScript checks without deploying resources. Run `make help` for all targets.

[GitHub Actions](https://github.com/prkhunti/VendorLens-Next/actions/workflows/ci.yaml)
also builds the Python distribution, exercises an installed wheel outside the checkout
on Linux and Windows, and runs `make smoke` on Linux. The manual
[Local Qwen review](https://github.com/prkhunti/VendorLens-Next/actions/workflows/qwen.yaml)
workflow runs `make qwen-smoke` separately so normal CI needs no model download.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Installation rejects the Python version | Check `python3 --version` and create a fresh environment with Python 3.12 or newer. |
| `vendorlens` is missing | Activate the environment used for installation or run the executable directly from `.venv/bin` or `.venv\Scripts`. |
| CLI exits with code 2 | Check the JSON, document titles and size limits. Choose a new output path. Validation errors omit private input. |
| Ollama fails to respond | Check `ollama list`, the selected tag and `OLLAMA_BASE_URL`. In Docker run `docker compose --env-file .env -f infra/docker-compose.yaml -f infra/docker-compose.qwen.yaml logs ollama`. |
| Docker reports a port conflict | Free ports 8000, 8001 and 6379. To change PostgreSQL’s host port, edit `POSTGRES_HOST_PORT` in `.env` and restart. |
| The API fails to start | Check `make logs-api` and the [local runbook](docs/runbooks/local-development.md). Check existing `.env` settings against the template. |
| A business endpoint rejects the request | Include the actor, tenant and role headers for local development. Use a different actor with the approver role for approval. |

## Repository Structure

```text
VendorLens-Next/
├── apps/
│   ├── cli/                    # demo, case creation, review and export
│   ├── api/                    # FastAPI routes, dependencies, migrations
│   ├── agent_runtime/          # AgentCore-compatible LangGraph entry point
│   ├── approval_status/        # private Step Functions polling Lambda
│   ├── mcp_server/             # approval-gated MCP execution service
│   ├── outbox_worker/          # transactional outbox dispatcher
│   └── worker/                 # document-ingestion worker boundary
├── configs/                    # prompts, routing, and LiteLLM configuration
├── docs/
│   ├── adr/                    # architecture decision records
│   ├── architecture/           # system boundaries and request flow
│   ├── runbooks/               # local and AWS operating instructions
│   └── threat-model/           # assets, trust boundaries, and invariants
├── infra/
│   ├── iac/                    # isolated demo and production AWS CDK stacks
│   ├── docker-compose.yaml     # base PostgreSQL, Redis, API, and profiles
│   └── docker-compose.dev.yaml # hot-reload overlay
├── packages/
│   ├── vendorlens/             # Python SDK, evidence checks and Markdown reports
│   ├── governance/             # proposal, approval, and execution lifecycle
│   ├── graphs/                 # bounded supplier-review workflow
│   ├── identity/               # development and OIDC authentication
│   ├── model_gateway/          # deterministic and live-provider adapters
│   ├── outbox/                 # leased delivery and retry policy
│   ├── persistence/            # SQLAlchemy models and repositories
│   ├── retrieval/              # parsing, chunking, embeddings, and search
│   ├── schemas/                # shared typed contracts
│   └── workflows/              # approval workflow adapters
├── scripts/                    # Docker-backed startup wrappers and smoke checks
├── tests/                      # unit, integration, evaluation, and safety tests
├── Makefile                    # Docker-backed runtime, test, and CDK commands
└── pyproject.toml              # dependencies and tool configuration
```

## Architecture Notes

- [Local review and Python SDK](docs/local-review.md)
- [Local development runbook](docs/runbooks/local-development.md)
- [System architecture](docs/architecture/overview.md)
- [Cognitive and business orchestration boundary](docs/adr/0001-orchestration-boundaries.md)
- [Provider access decision](docs/adr/0002-model-access.md)
- [Governed enterprise actions](docs/adr/0003-governed-actions.md)
- [Transactional outbox](docs/adr/0004-transactional-outbox.md)
- [PostgreSQL LangGraph checkpoints](docs/adr/0005-langgraph-postgres-checkpoints.md)
- [Production approval polling](docs/adr/0006-production-approval-status-polling.md)
- [Threat model](docs/threat-model/initial.md)

## AWS Deployment

AWS is optional. The demo stack uses deterministic generation and ephemeral memory.
The production template provisions billable infrastructure, including a private
Multi-AZ database. Review the [architecture diagrams](docs/architecture/aws.md) and
[deployment runbook](docs/runbooks/aws-deployment.md) before deploying either stack.
Verify account eligibility and costs separately. Existing `SupplierAssurance` resource
names and the `supplier_assurance` database name remain for compatibility.

## Status And Limitations

- VendorLens is early-stage software. Production deployment and operational readiness
  have not been established.
- Live specialists each identify at most one risk. Passages are ranked by domain keywords
  and the selected passage is copied from the source. A model may overlook risks or
  choose an irrelevant passage. A high or critical finding blocks an `approve` recommendation.
- Keyword rules can miss risks or misread negation. A literal quotation match verifies
  that the words occur in the source. A person still needs to assess meaning and completeness.
  Local reports are unsigned and cannot authorize a supplier decision.
- The deterministic provider proves workflow behavior and safety rules; it does not measure live
  model quality.
- The demo CDK stack is intentionally ephemeral and excludes durable, billable production
  services. A Lambda cold start or redeployment can erase its in-memory state.
- The production CDK stack is an implemented architecture and deployment definition, not evidence
  of a live production deployment or operational readiness.
- Original-document upload to S3, queued Docling ingestion, and page-level citation coordinates
  remain roadmap work.
- The enterprise supplier adapter is an in-memory demonstration boundary rather than a real
  external-system integration.
- The production approval workflow polls committed state every five minutes; a callback bridge is
  a future latency optimization, not the current deployed path.
- Live-provider behavior depends on exact model versions, prompts, quotas, regional availability,
  data-classification controls, and release evaluation.
- Performance, disaster recovery, penetration, model-quality, and operational-readiness testing
  are still required before describing the whole platform as production-ready.

## Roadmap

1. Add S3 upload handling, a Docling worker queue, and citation coordinates.
2. Route API review execution through the stable AgentCore Runtime endpoint and expose the MCP
   service through AgentCore Gateway.
3. Add an actual supplier sandbox API and Step Functions callback-token ingestion.
4. Add OpenSearch hybrid retrieval, OpenTelemetry, Langfuse, Ragas, Promptfoo, and ShipEval.

See [the system overview](docs/architecture/overview.md) for system boundaries and delivery sequencing.

## Project Policies

External issues and pull requests are welcome. Start with the [contribution backlog](docs/contribution-backlog.md),
[roadmap](ROADMAP.md), [framework guidance](frameworks/README.md), or [connector guidance](connectors/README.md).

- [Code of conduct](CODE_OF_CONDUCT.md)
- [Changelog](CHANGELOG.md)
- [Contributing policy](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [MIT License](LICENSE)

## Maintainer

Maintained by [Prakash Khunti](https://github.com/prkhunti).
