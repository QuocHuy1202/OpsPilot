# OpsPilot Implementation Plan

> Status: Approved (Phase 1 in progress)  
> Specification: [README.md](../README.md) | Contract: [AGENTS.md](../AGENTS.md)  
> ADRs: [ADR-0001](adr/0001-llm-provider-abstraction-litellm.md), [ADR-0002](adr/0002-observability-otel-postgres.md), [ADR-0003](adr/0003-isolated-sandbox-executor.md), [ADR-0004](adr/0004-approval-policy-and-sod.md), [ADR-0005](adr/0005-git-metadata-fixture-provider.md)

## 1. Confirmed Architectural Decisions

1. **LLM Provider & Model ([ADR-0001](adr/0001-llm-provider-abstraction-litellm.md)):**
   - OpenAI as default provider, abstracted via **LiteLLM** (`LLMGateway` interface).
   - Mini-tier models supporting tool calling and structured output; separate env configuration for dev (`LLM_MODEL`) and eval (`EVAL_LLM_MODEL`).
   - Zero hardcoded model IDs, API keys, or providers in source code; portable to Gemini, Anthropic, Ollama, or OpenRouter via env config without changing business logic or LangGraph workflow.
2. **Observability ([ADR-0002](adr/0002-observability-otel-postgres.md)):**
   - **OpenTelemetry + PostgreSQL** (`agent_runs`, `agent_steps`, `tool_calls`, `audit_logs`) for MVP.
   - Structured JSON logging with correlation/trace IDs; strict redaction of API keys, credentials, and sensitive data.
   - **Langfuse** included only as an optional Docker Compose profile (`--profile langfuse`); core app must work without Langfuse.
3. **Sandbox Executor ([ADR-0003](adr/0003-isolated-sandbox-executor.md)):**
   - Independent internal `sandbox-executor` service: non-root, resource limits, network isolation, no host Docker socket, no privileged container, no arbitrary shell, no host filesystem or production access.
   - Separate **sandbox database** isolated from the application database.
   - Typed allowlisted operations only; internal auth, Pydantic validation, execution timeout, idempotency, audit logging, and re-verification of approval + policy at execution boundary.
4. **Approval Policy ([ADR-0004](adr/0004-approval-policy-and-sod.md)):**
   - `ALLOW_SELF_APPROVAL=false` and `REQUIRE_APPROVAL_FOR_MUTATIONS=true` by default.
   - Seed two dev/test accounts (`investigator` and `approver`); enforce RBAC and separation of duties.
   - Approval bound to immutable `version` + `plan_hash` + `expires_at`; plan edits invalidate prior approvals (`409 Conflict`).
5. **Git Metadata ([ADR-0005](adr/0005-git-metadata-fixture-provider.md)):**
   - `GitProvider` interface with `LocalGitFixtureProvider` for MVP, reading from a mounted **read-only Git fixture repository** and explicit deployment manifests/fixtures (never inferring deployments from commit timestamps).

## 2. Service Boundaries & Security Constraints

| Boundary | Responsibility | Security & Isolation Constraints |
|---|---|---|
| `frontend` (React + TS) | Dashboard, SSE timeline, approval dialog, reports, eval UI | No direct DB/tool access; Bearer JWT only; never renders raw chain-of-thought or unredacted secrets. |
| `api` (FastAPI) | Auth, RBAC, project/integration/incident/approval REST APIs, SSE | Enforces project membership, input validation, SSRF allowlist, webhook HMAC + replay check, `Idempotency-Key`, and `409` on stale approvals. |
| `worker` (Celery + LangGraph) | Async investigation orchestration, tool execution, checkpointing | Derives `project_id` from run record (never LLM); enforces budgets, retries, redaction, and untrusted-data framing. |
| `sandbox-executor` | Allowlisted sandbox remediation (`restart_sandbox_service`, `apply_sandbox_migration`, `run_verification`) | Non-root, no Docker socket, no shell, internal auth, re-verifies approval + `plan_hash` + expiry at boundary, targets only isolated sandbox DB/service. |
| `postgres` (App DB) | Application state, RBAC, evidence, approvals, audit logs, checkpoints | Internal network only; never exposed publicly; separate from `sandbox-postgres`. |
| `demo-system` | `orders-api`, `payment-api`, `sandbox-postgres`, `fault-injector` | Isolated demo target; `fault-injector` ground truth inaccessible to agent tools. |

## 3. Environment Variable Specification

All secrets and model settings are injected via environment variables (`.env` is gitignored; `.env.example` contains safe placeholders only):

| Variable | Purpose | Default / Example |
|---|---|---|
| `APP_ENV` | Runtime environment (`development`, `test`) | `development` |
| `LOG_LEVEL` | Structured log level | `INFO` |
| `JWT_SECRET_KEY` | Signing key for Bearer JWTs | `CHANGE_ME_DEV_ONLY` |
| `JWT_ALGORITHM` / `JWT_EXPIRE_MINUTES` | Token signing algorithm & TTL | `HS256` / `60` |
| `WEBHOOK_SIGNING_SECRET` | HMAC secret for Alertmanager webhooks | `CHANGE_ME_WEBHOOK_SECRET` |
| `INTERNAL_SANDBOX_TOKEN` | Service-to-service auth token for `sandbox-executor` | `CHANGE_ME_SANDBOX_TOKEN` |
| `DATABASE_URL` | Application PostgreSQL DSN (`psycopg`) | `postgresql+psycopg://opspilot:CHANGE_ME@postgres:5432/opspilot` |
| `SANDBOX_DATABASE_URL` | Isolated sandbox PostgreSQL DSN | `postgresql+psycopg://sandbox:CHANGE_ME@sandbox-postgres:5432/orders_sandbox` |
| `REDIS_URL` | Celery broker & SSE/cache Redis URL | `redis://redis:6379/0` |
| `LLM_PROVIDER` | Default LiteLLM provider | `openai` |
| `LLM_MODEL` | Default dev model ID (tool-calling + structured output) | `gpt-4o-mini` |
| `EVAL_LLM_MODEL` | Evaluation model ID override | `gpt-4o-mini` |
| `LLM_API_BASE` | Optional custom OpenAI-compatible/Ollama base URL | _(empty)_ |
| `LLM_API_KEY` | Provider API key (never committed) | _(empty)_ |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | Per-call timeout & transient read retry limit | `30` / `2` |
| `MAX_TOOL_CALLS` / `MAX_ITERATIONS` | Per-run tool & planning caps | `15` / `8` |
| `TOOL_TIMEOUT_SECONDS` | Per-tool execution timeout | `15` |
| `INVESTIGATION_TIMEOUT_SECONDS` | Total investigation budget (excluding approval wait) | `120` |
| `MAX_RUN_TOKENS` / `MAX_RUN_COST_USD` | Token & USD cost budget per run | `20000` / `0.25` |
| `ALLOW_SELF_APPROVAL` | Enforce separation of duties | `false` |
| `REQUIRE_APPROVAL_FOR_MUTATIONS` | Require explicit approval before sandbox mutations | `true` |
| `ALLOW_PRODUCTION_MUTATIONS` | Hard guard against production writes in MVP | `false` |
| `GIT_FIXTURE_PATH` | Read-only mounted Git fixture repo path | `/fixtures/demo-repo` |
| `OTEL_SERVICE_NAME` / `OTEL_EXPORTER_OTLP_ENDPOINT` | OpenTelemetry service & optional collector | `opspilot-api` / _(empty)_ |

## 4. Phases, Milestones, and Actionable Tasks

### Phase 1: Project Initialization and Infrastructure Foundation
**Milestone:** Reproducible local workspace with Git, env spec, linting/typechecking/test harness, and base Docker Compose skeleton.

| ID | Task | Status | Affected Files | Acceptance Criteria |
|---|---|---|---|---|
| P1-01 | Initialize Git repository, `.gitignore`, and `.env.example` | Done | `.gitignore`, `.env.example` | `.env`, caches, and secrets are ignored; `.env.example` includes all variables in Section 3 with `CHANGE_ME` placeholders. |
| P1-02 | Scaffold `backend/` (`pyproject.toml`, FastAPI health app, `ruff`, `mypy`, `pytest`) | Done | `backend/pyproject.toml`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/tests/test_smoke.py` | `ruff check`, `mypy app`, and `pytest` pass; `/health` returns `200 OK` without exposing secrets. |
| P1-03 | Scaffold `frontend/` (React, TypeScript, Tailwind, Vite, ESLint) | Done | `frontend/package.json`, `frontend/tsconfig.json`, `frontend/src/App.tsx`, `frontend/src/main.tsx` | `npm run lint`, `npm run typecheck`, and `npm run build` pass cleanly. |
| P1-04 | Create `compose.yaml` (core `postgres`, `sandbox-postgres`, `redis`, `api`, `frontend`, plus optional `langfuse` profile), `Makefile`, and GitHub Actions CI | Done | `compose.yaml`, `Makefile`, `.github/workflows/ci.yml` | `docker compose config` validates cleanly; `postgres`, `sandbox-postgres`, and `redis` define healthchecks and named volumes without public DB exposure; CI runs backend & frontend checks. |

---

### Phase 2: Demo System, Telemetry & Fault Injector
**Milestone:** Reproducible `orders-api` and `payment-api` with Prometheus/Loki telemetry, read-only Git fixture repo, and isolated `fault-injector` for `S01`–`S07`.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P2-01 | Build `demo-system/orders-api`, `payment-api`, and `sandbox-postgres` seed data | `demo-system/*`, `compose.yaml` | Services start with `/health` and `/orders`; deterministic seed data is clearly labeled synthetic. |
| P2-02 | Configure Prometheus & Loki/Promtail telemetry | `infra/prometheus/*`, `infra/loki/*`, `compose.yaml` | Prometheus scrapes `api_p95_latency`; Loki ingests structured JSON logs with `service_id` and `level`. |
| P2-03 | Create local read-only Git fixture repo + deployment manifests | `demo-system/git-fixture/*`, `demo-system/deployments/*` | Real Git commit history & explicit deployment manifests exist for `S01`–`S07` scenarios. |
| P2-04 | Build isolated `demo-system/fault-injector` for `S01`–`S07` | `demo-system/fault-injector/*` | Triggers and resets all 7 scenarios; stores ground truth isolated from agent tools. |

---

### Phase 3: Core Backend, Database Schema & Auth/RBAC
**Milestone:** 16-table PostgreSQL schema, JWT + RBAC + separation-of-duties accounts, project isolation, integration allowlists, and signed alert webhooks.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P3-01 | Implement SQLAlchemy models, Alembic migrations, and dev seed (`investigator`, `approver`) | `backend/app/db/*`, `backend/migrations/*`, `backend/app/db/seed.py` | `alembic upgrade head` creates all 16 tables + constraints/indexes; seed creates `investigator` and `approver` dev users. |
| P3-02 | Implement JWT auth, RBAC, project isolation, and structured error handler | `backend/app/core/auth.py`, `backend/app/core/security.py`, `backend/app/api/v1/auth.py` | Cross-project access and unauthorized roles fail closed with `403 FORBIDDEN` and `request_id`. |
| P3-03 | Implement Project, Service, and Integration CRUD + health test + SSRF/secret protection | `backend/app/api/v1/projects.py`, `backend/app/api/v1/integrations.py`, `backend/app/core/policy.py` | Secrets stored as `secret_ref` and never returned; disallowed/SSRF endpoints blocked. |
| P3-04 | Implement Incidents & signed Alertmanager webhook with deduplication | `backend/app/api/v1/incidents.py`, `backend/app/api/v1/webhooks.py`, `backend/app/services/incident_service.py` | HMAC + replay check enforced; duplicate fingerprints update open incidents without auto-closing on resolved alerts. |

---

### Phase 4: Read-Only Tool Registry & First Vertical Slice Agent
**Milestone:** Working single-agent LangGraph loop diagnosing at least 3 seeded faults with cited `ev_*` evidence, OpenTelemetry + Postgres tracing, and budget caps.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P4-01 | Implement integration clients (Prometheus, Loki, read-only Postgres diagnostics, `GitProvider` + `LocalGitFixtureProvider`) | `backend/app/integrations/*` | Enforces timeouts (`<= 15s`), bounded results, read-only `EXPLAIN` (no `ANALYZE`), and real `git diff` / deployment manifest reads. |
| P4-02 | Implement Pydantic-validated read-only Tool Registry, redaction, and typed errors | `backend/app/agent/tools/*`, `backend/app/core/redaction.py` | All 8 read tools derive scope from run context, redact secrets, and emit typed error codes. |
| P4-03 | Implement LiteLLM `LLMGateway`, OpenTelemetry + Postgres tracing, and Budget/Retry controller | `backend/app/agent/llm.py`, `backend/app/agent/budget.py`, `backend/app/observability/*` | Tracks tokens, cost, latency, trace IDs in Postgres; enforces caps (`15/8/120s/20k/$0.25`) and max 2 read retries. |
| P4-04 | Implement LangGraph `AgentState` and read-only investigation graph | `backend/app/agent/state.py`, `backend/app/agent/graph.py`, `backend/app/agent/nodes/*` | Diagnoses `S01`, `S02`, `S03` with `ev_*` citations; returns `inconclusive` on `S06`; resists `S07` prompt injection; never stores chain-of-thought. |

---

### Phase 5: Async Execution, Checkpoints, SSE & Cancellation
**Milestone:** Non-blocking Celery + Redis execution, Postgres LangGraph checkpoints, SSE progress streaming, and cooperative cancellation.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P5-01 | Configure Celery worker, Redis broker, and Postgres checkpointer | `backend/app/workers/*`, `backend/app/agent/checkpointer.py` | `POST /api/v1/incidents/{id}/runs` returns `202` with `Idempotency-Key`; checkpoints persist per `run_id`. |
| P5-02 | Implement SSE stream (`GET /runs/{id}/events`) with auth and `Last-Event-ID` reconnect | `backend/app/api/v1/runs.py`, `backend/app/services/event_stream.py` | Authorized clients receive redacted, replayable events; unauthorized requests return `403`. |
| P5-03 | Implement cooperative cancellation (`POST /runs/{id}/cancel`) and LLM outage recovery | `backend/app/api/v1/runs.py`, `backend/app/agent/graph.py` | Run cancels cleanly between nodes; LLM outage preserves collected evidence and marks run `failed`. |

---

### Phase 6: Approval Gate, Isolated Sandbox Remediation & Verification
**Milestone:** Separation-of-duties approval bound to `plan_hash` + `expires_at`, isolated `sandbox-executor`, verification, rollback, and reports.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P6-01 | Implement `propose` & `approval_interrupt` nodes and `POST /api/v1/plans/{id}/approval` | `backend/app/agent/nodes/propose.py`, `backend/app/api/v1/approvals.py`, `backend/app/services/approval_service.py` | Enforces `ALLOW_SELF_APPROVAL=false`, RBAC, `plan_hash` + `expires_at`, atomic `409` on stale/expired plans, and `audit_logs`. |
| P6-02 | Build isolated `sandbox-executor` service (non-root, no Docker socket, allowlist only) | `backend/app/sandbox/*`, `compose.yaml` | Internal auth + policy check at boundary; executes only `restart_sandbox_service`, `apply_sandbox_migration`, and `run_verification` against sandbox DB/service. |
| P6-03 | Implement `execute_sandbox`, `verify`, rollback/escalation, and Markdown reports | `backend/app/agent/nodes/execute_sandbox.py`, `backend/app/agent/nodes/verify.py`, `backend/app/services/report_service.py` | Verification pass -> `completed`; fail -> approved rollback or escalation; report includes before/after metrics and limitations. |

---

### Phase 7: React Dashboard, Evaluation Suite, Security Tests & Docs
**Milestone:** Complete UI, 50–100 scenario benchmark vs baselines, security/E2E verification, and synced documentation.

| ID | Task | Affected Files | Acceptance Criteria |
|---|---|---|---|
| P7-01 | Build React TypeScript UI (Login, Dashboard, Integrations, Incidents, Investigation SSE, Approval Dialog, Report, Evaluation) | `frontend/src/*` | All screens handle loading/empty/failed/cancelled/inconclusive states; zero fabricated metrics; `npm run build` & typecheck pass. |
| P7-02 | Build 50–100 scenario instances (`S01`–`S07` dev & held-out) + evaluation runner | `evaluation/*` | `make eval` compares agent vs fixed workflow & tool-less LLM; outputs actual accuracy, precision, latency, cost, and unauthorized action rate. |
| P7-03 | Implement Security, Integration, and Playwright E2E test suites + sync docs | `backend/tests/security/*`, `frontend/e2e/*`, `docs/architecture.md`, `docs/threat-model.md`, `docs/api.md`, `README.md` | Cross-project, replay, SSRF, prompt injection, stale approval, and sandbox boundary tests pass; clean checkout reproducible via `Makefile`. |
