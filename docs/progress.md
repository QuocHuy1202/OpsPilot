# OpsPilot Implementation Progress

> Last updated: 2026-12-02

## Phase 1 — Infrastructure Foundation (`COMPLETED`)

| Area | Status | Notes |
|---|---|---|
| 3.1 Repository Initialization | COMPLETED | Monorepo directories, `.gitignore`, `.dockerignore`, `.editorconfig`, `.env.example`, `compose.yaml`, `Makefile`, `scripts/verify.{ps1,sh}` |
| 3.2 Backend Foundation | COMPLETED | FastAPI factory, Pydantic Settings, DI, `/api/v1`, global exception handler, structlog, correlation IDs, `/health`, `/ready`, async SQLAlchemy |
| 3.3 Database Foundation | COMPLETED | 12 Phase 1 ORM models + `sandbox_approvals` (`0002_sandbox_approvals`) |
| 3.4 Auth & Authorization | COMPLETED | bcrypt, JWT, expiration, RBAC (`viewer`, `investigator`, `approver`, `admin`), workspace isolation, dev seed (`investigator`, `approver`), `ALLOW_SELF_APPROVAL=false` |
| 3.5 Frontend Foundation | COMPLETED | Vite + React + TS + Tailwind + React Router + TanStack Query + Prettier/ESLint, Layout + ErrorBoundary + 7 pages (incl. Sandbox Lab) |
| 3.6 Docker Infrastructure | COMPLETED | All Compose services built, started, and healthy; dedicated host ports (`15173`, `18000`, `13000`, `13001`) |
| 3.7 LLM Provider Foundation | COMPLETED | LiteLLM `LLMGateway` with OpenAI default, budgets, timeout, retries, tool calling, structured output, mocked unit tests |
| 3.8 Observability Foundation | COMPLETED | OpenTelemetry tracing, Prometheus `/metrics`, PostgreSQL persistence, credential redaction |
| 3.9 CI Quality Gates | COMPLETED | GitHub Actions CI (`ruff`, `mypy`, `alembic --sql`, `pytest`, `eslint`, `prettier`, `tsc`, `vite build`, `compose build`) |

## Phase 2 — Sandbox & Incident Simulation (`COMPLETED`)

| Area | Status | Notes |
|---|---|---|
| Orders API Sandbox & Migrations | COMPLETED | `customers`, `products`, `orders`, `order_items` + `0001_orders_schema` on `sandbox-postgres` |
| Deterministic Seeder | COMPLETED | `small`, `default` (`10k` customers, `100k` orders, `299,706` items), and `perf` profiles via `asyncpg` `COPY` |
| Inventory Dependency Service | COMPLETED | `inventory-service-sandbox` (`8003`) for `INC-004` |
| Fault Framework & Executor | COMPLETED | `INC-001`–`INC-005`, lifecycle state machine, TTL auto-reset, internal token auth, allowlist |
| Bounded Load Generator | COMPLETED | `asyncio` + `httpx` with concurrency/RPS/duration caps & percentiles |
| Git & Ground-Truth Fixtures | COMPLETED | `scripts/init-git-fixture.py` (6 commits + `deployments.json`), `fixtures/evaluation/incident_scenarios.json` |
| Backend & Frontend Sandbox Lab | COMPLETED | Approval-gated activation (`ALLOW_SELF_APPROVAL=false`), audit logs, Sandbox Lab UI |
| Scenario Validation (`INC-001`–`005`) | COMPLETED | All 5 scenarios passed end-to-end (`scripts/validate-scenarios.py`) |

## Phase 3 — Tool Registry & MCP Integration (`COMPLETED`)

| Area | Status | Notes |
|---|---|---|
| Tool Contracts, Registry & Gateway | COMPLETED | `ToolRegistry` (20 `read_only` tools), `ToolExecutionGateway` lifecycle, budgets, timeouts, retries, redaction, truncation |
| DB Migration & Read-Only Role | COMPLETED | `0003_tool_calls_phase3` (nullable `run_id`, provenance columns), `sandbox_readonly` role in `sandbox-postgres` |
| Providers (Metrics/Logs/DB/Git/Health/Trace) | COMPLETED | Live Prometheus, ring-buffer logs, `sandbox_readonly` Postgres, local Git fixture, HTTP probes, OTel span buffer |
| MCP Server & LiteLLM Adapter | COMPLETED | Official `mcp` 1.30.0 (`initialize`, `tools/list`, `tools/call`), `to_litellm_tools` + `execute_litellm_tool_call` |
| REST Tool APIs & Tool Playground | COMPLETED | `/workspaces/{id}/tools*`, `/tool-calls*`, `ToolPlaygroundPage.tsx` (`/tools`) |
| Automated Tests & Live Validation | COMPLETED | `21 passed` backend tests, frontend lint/format/typecheck/build, `20/20` tools + `5/5` scenarios passed via `scripts/validate-tools.py` |

## Phase 4 — Hierarchical Multi-Agent Core (`COMPLETED` with Real LLM `BLOCKED`)

| Area | Status | Notes |
|---|---|---|
| ADR-0006 & Agent Registry | COMPLETED | 7 agents (`supervisor`, 5 specialists, `critic_agent`) + Phase 5–7 extension protocols |
| LangGraph Workflow & State | COMPLETED | `Send` parallel fan-out, typed reducers, dynamic replanning, Critic review |
| Budget, Evidence & Security | COMPLETED | Concurrency-safe `BudgetManager`, evidence ref validation, per-agent tool allowlists |
| Checkpoints, Worker & SSE | COMPLETED | `AsyncPostgresSaver`, Redis `worker` service, `0004_investigations_phase4`, SSE `/events`, cancel & resume |
| Frontend Investigations View | COMPLETED | `InvestigationsPage.tsx` (`/investigations`) + `Investigate` action on `IncidentsPage.tsx` |
| Automated Tests & Test-Provider Validation | COMPLETED | `28 passed` backend tests, frontend build PASS, `5/5` scenarios `COMPLETED` (`ACCEPT`) via `scripts/validate-multi-agent.py --mode test-provider` |
| Real LLM Validation (`--mode litellm`) | BLOCKED | `LLM_API_KEY` not configured; no paid external calls made |

## Phase 7: Verification Agent & Long-term Memory
| Deliverable | Status | Notes |
|---|---|---|
| Phase 6 Quality Gate | COMPLETED | Verified execution receipts, pre/post state, `reset_scenario` separation, and `INC-002` safe `BLOCKED` |
| ADR-0009, ADR-0010 & 10th Agent (`verification_agent`) | COMPLETED | `VerificationAgent` implementing `VerificationAgentInterface`, registered in `AgentRegistry` |
| Verification Domain (`backend/app/agent/verification/`) | COMPLETED | Criteria engine, workload comparability, sustained recovery, regression, recurrence, Critic review, human closure |
| Long-term Memory (`backend/app/memory/`) | COMPLETED | Episodic, Semantic, Procedural extraction, quality gates, sanitization, lexical + optional RRF hybrid retrieval |
| DB Migration, APIs, Supervisor Memory & Frontend | COMPLETED | `0007_verification_memory_phase7`, `/verification*` & `/memory*` APIs, `InvestigationsPage` Verification Center, `MemoryPage` (`/memory`) |
| Automated Tests & Live Validation | COMPLETED | Backend tests + `scripts/validate-verification.py` & `scripts/validate-memory.py` |
| Real LLM & Real Embedding Validation | BLOCKED | `LLM_API_KEY` not configured and `MEMORY_EMBEDDINGS_ENABLED=false`; semantic embeddings & autonomous LLM accuracy unverified |

## Phase 8: Multi-Agent Dashboard & Visualization
| Deliverable | Status | Notes |
|---|---|---|
| Phase 7 Quality Gate (`RecoveryAttribution`) | COMPLETED | Added `recovery_attribution` (`AGENT_REMEDIATED`, `HUMAN_REMEDIATED`, `EXTERNAL_RECOVERY`, `EVALUATOR_CLEANUP`, `RECOVERY_NOT_CONFIRMED`) & blocked memory promotion on cleanup/external outcomes |
| ADR-0011 & Dashboard Docs | COMPLETED | `docs/adr/0011-dashboard-and-visualization.md`, `docs/dashboard-architecture.md`, `docs/dashboard-metrics.md`, `docs/agent-studio.md` |
| Backend Dashboard & Graph APIs | COMPLETED | `backend/app/api/v1/dashboard.py`: `/dashboard/overview`, `/dashboard/agents`, `/dashboard/services`, `/dashboard/usage`, `/dashboard/search`, `/investigations/{id}/graph`, `/remediation/approvals`, `/observability/summary` |
| Frontend Shell, Theme & Visualization | COMPLETED | `@xyflow/react` `AgentGraphCanvas`, `recharts` analytics, Dark/Light `ThemeProvider`, grouped sidebar, global search, `useInvestigationStream` SSE hook, Agent Studio, Approvals Inbox, Services, Observability, Analytics |
| Automated Tests & Live Validation | COMPLETED | `test_dashboard_and_attribution.py`, `DashboardPage.test.tsx` (Vitest), `scripts/validate-dashboard.py` |
| Real LLM Validation (`--mode litellm`) | BLOCKED | `LLM_API_KEY` not configured; usage analytics honestly reports `UNAVAILABLE_NO_LLM_KEY` / `DETERMINISTIC_TEST_ONLY` |

## Phase 9: Multi-Agent Evaluation & Benchmark
| Deliverable | Status | Notes |
|---|---|---|
| Phase 8 Quality Gate | COMPLETED (Browser BLOCKED) | Backfilled 5 historical `VerificationRunRecord` rows with `AuditLog` entries; verified DB-vs-Dashboard counts match; Playwright/Chrome remote debugging `BLOCKED` |
| ADR-0012 & Evaluation Docs | COMPLETED | `docs/adr/0012-evaluation-and-benchmark-framework.md`, `docs/evaluation-architecture.md`, `docs/evaluation-dataset.md`, `docs/evaluation-metrics.md` |
| Isolated `evaluation/` Package | COMPLETED | 100-case `v1.0.0` dataset (9 families, 40/30/30 splits), ground-truth isolation, `E01`–`E06`, Single-Agent baseline, `TelemetryReplayProvider`, scoring engine, stats, artifact generator |
| Evaluation REST API & UI | COMPLETED | `backend/app/api/v1/evaluations.py` (`approver`/`admin` RBAC), `EvaluationPage.tsx` (`/evaluation`) |
| Automated Tests & Validation | COMPLETED | `test_evaluation_framework.py`, `EvaluationPage.test.tsx`, `scripts/run-benchmark.py`, `scripts/validate-evaluation.py` |
| Real LLM & Embedding Benchmarks | BLOCKED | `LLM_API_KEY` not configured & `MEMORY_EMBEDDINGS_ENABLED=false`; `REAL_LLM` fails closed with `BLOCKED` |

## Phase 10: Production Hardening, Deployment & Public Release (`v1.0.0-rc.1`)
| Deliverable | Status | Notes |
|---|---|---|
| Phase 9 Quality Gate | COMPLETED (Browser/LLM BLOCKED) | Verified 5/5 historical `VerificationRunRecord` provenance (`plan_id`, `CONSUMED`, independent approver, `SUCCEEDED`) |
| Config, Health Probes & Rate Limit | COMPLETED | `validate_production_safety()`, `/health/live` & `/health/ready`, HTTP `429` `RateLimiter` |
| Prod/Demo Compose & Reverse Proxy | COMPLETED | `compose.prod.yaml`, `compose.demo.yaml`, `infra/caddy/Caddyfile`, `.env.production.example`, `.env.demo.example`, `infra/prometheus/alerts.yml` |
| Backup/Restore & Deploy Scripts | COMPLETED | `backup-postgres.sh`, `restore-postgres.sh`, `verify-backup.sh` (verified local restore `66` incidents), `deploy.sh`, `rollback-release.sh` |
| Security & Performance Checks | COMPLETED | `npm audit` (`0` vulnerabilities), bounded load test (`80` reqs, `79.16 rps`, `p50=105.42ms`, `p95=311.52ms`, `0` errors) |
| Docs, Release Candidate & CI | COMPLETED | `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `ADR-0013`, `docs/deployment.md`, `docs/production-readiness.md`, `README.md` |
| Real LLM, Embeddings & Browser E2E | BLOCKED | `LLM_API_KEY` not configured; `MEMORY_EMBEDDINGS_ENABLED=false`; Playwright/Chrome DevTools unavailable locally |

## Phase 11: Antigravity & Codex Agent Runtime Integration
| Deliverable | Status | Notes |
|---|---|---|
| Official Runtime Capability Audit | COMPLETED | Verified **Antigravity IDE `1.107.0`** installed on Windows; `agy` CLI & `codex` CLI absent on PATH (`NOT_INSTALLED` / `UNSUPPORTED`) |
| ADR-0014 & Runtime Docs | COMPLETED | `docs/adr/0014-antigravity-and-codex-agent-runtimes.md`, `docs/ai-runtime-architecture.md`, `docs/antigravity-mcp-setup.md` |
| `AgentRuntime` Abstraction (`backend/app/agent/runtime/`) | COMPLETED | `DeterministicTestRuntime`, `LiteLLMRuntime`, `AntigravityInteractiveRuntime`, `AntigravityDelegatedRuntime`, `CodexAppServerRuntime`, `AgentRuntimeRegistry` |
| External Task Leases & MCP Task Tools | COMPLETED | `backend/app/agent/external_tasks/service.py`, `backend/app/api/v1/runtimes.py`, `backend/app/mcp/task_tools.py` (9 task tools + 20 read-only tools), evidence provenance check |
| Antigravity Skill & Windows Connector | COMPLETED | `.agent/skills/opspilot-investigator/SKILL.md`, `integrations/local-agent-connector/connector.py`, PowerShell setup/probe scripts |
| Frontend Runtime Settings & Waiting UX | COMPLETED | `SettingsPage.tsx` (probed runtime cards), `InvestigationsPage.tsx` (`WAITING_FOR_USER` Antigravity MCP banner) |
| Live Antigravity MCP Connectivity | COMPLETED | `scripts/validate-antigravity-integration.py` verified `/runtimes`, `tools/list` (29 MCP tools), and real `check_service_health` MCP call |
| Real Unattended Delegation & Codex E2E | BLOCKED / NOT_INSTALLED | Standalone `agy` CLI & `codex` CLI not installed on host PATH; `antigravity_interactive` is operational via Antigravity IDE |

## Phase 11.1: Autonomous Runtime & LangGraph Resume
| Deliverable | Status | Notes |
|---|---|---|
| Phase 11 Quality Gate (LangGraph Resume) | COMPLETED | `run_specialist_node` uses `langgraph.types.interrupt(...)` & `Command(resume=...)`; `submit_external_task_result` triggers resume through `RCA -> Critic -> COMPLETED` |
| Readiness States & Settings UI | COMPLETED | Added `INTERACTIVE_READY`, `AUTONOMOUS_READY`, `MCP_CONNECTED`, `AUTHENTICATION_REQUIRED`, `INSTALLED`, `autonomous_supported` |
| Unified Windows Startup Scripts | COMPLETED | `scripts/start-opspilot.ps1`, `scripts/stop-opspilot.ps1`, `scripts/status-opspilot.ps1` |
| Security & Resume Regression Tests | COMPLETED | `test_phase11_1_langgraph_resume_and_security.py` (dynamic interrupt/resume, cross-workspace, impersonation, stale version, lease expiry) |
| Real `INC-001` Antigravity Pilot | NOT_RUN | Awaiting user MCP connection & quota authorization; unattended `agy`/`codex` CLIs `NOT_INSTALLED` |

## Phase 12: Advanced Multi-Agent Optimization
| Deliverable | Status | Notes |
|---|---|---|
| ADR-0015 & Optimization Docs | COMPLETED | `docs/adr/0015-multi-agent-optimization.md`, `docs/multi-agent-optimization.md`, `docs/optimization-evaluation.md` |
| Optimization Core (`backend/app/agent/optimization/`) | COMPLETED | Complexity assessment, adaptive routing, DAG validation, task dedup, bounded `ToolResultCache`, context compression, early stopping, agent contributions |
| Optimization REST API & UI | COMPLETED | `/optimization/policy` (`approver`/`admin` RBAC, `safety_controls_locked=True`), `/investigations/{id}/optimization`, `SettingsPage.tsx` |
| `OPT-01`..`OPT-07` Deterministic Benchmark | COMPLETED | `validation` split (`34` cases): `-59.31%` specialists, `-88.77%` tool calls, `-29.59%` median context bytes (`Top-1`: `1.0` -> `0.8` trade-off documented) |
| Automated Tests & Live Validation | COMPLETED | `test_phase12_optimization.py`, `scripts/validate-optimization.py`, `scripts/benchmark-optimization.py` |
| Real-Model Optimization Benchmark | NOT_RUN / BLOCKED | `LLM_API_KEY` not configured; real Antigravity `INC-001` pilot awaiting user MCP connection & quota authorization |

## Phase 5: Root Cause Analysis Agent
| Deliverable | Status | Notes |
|---|---|---|
| ADR-0007 & 8th Agent (`root_cause_agent`) | COMPLETED | `docs/adr/0007-root-cause-analysis-agent.md`, `RootCauseAgent` implementing `RootCauseAgentInterface` |
| RCA Domain (`backend/app/agent/rca/`) | COMPLETED | Typed contracts, hypothesis lifecycle & deduplication, evidence quality & independence grouping, heuristic scoring (`rca-heuristic-v1`), UTC timeline, causal graph validation, deterministic Critic validation, `RootCauseReport` + Phase 6 `RemediationHandoff` |
| LangGraph RCA & Critic Integration | COMPLETED | `root_cause_analysis` + `rca_critic_review` nodes, bounded Supervisor follow-up loop |
| DB Migration & REST APIs | COMPLETED | `0005_rca_phase5` (`rca_reports`, `rca_hypotheses`, `rca_hypothesis_evidence`, `rca_reviews`), 7 `/rca*` endpoints |
| Frontend RCA View | COMPLETED | `InvestigationsPage.tsx` RCA Overview, Hypothesis Ranking, Causal Graph, Evidence Matrix, Critic Review |
| Automated Tests & Live Validation | COMPLETED | Backend `35 passed`, frontend build PASS, `scripts/validate-rca.py --mode test-provider` |
| Real LLM RCA Validation (`--mode litellm`) | BLOCKED | `LLM_API_KEY` not configured; autonomous LLM RCA accuracy unverified |

## Phase 6: Remediation Agent & Human Approval
| Deliverable | Status | Notes |
|---|---|---|
| Phase 5 Quality Gate (`INC-003` & `INC-005`) | COMPLETED | Fixed DB follow-up & EXPLAIN sequential scan parsing; `5/5` scenarios `top1=True` in `test-provider` mode |
| ADR-0008 & 9th Agent (`remediation_agent`) | COMPLETED | `docs/adr/0008-remediation-agent-and-human-approval.md`, `RemediationAgent` implementing `RemediationAgentInterface` |
| Remediation Domain & Action Registry | COMPLETED | Eligibility gate, deterministic risk floors, canonical SHA-256 `plan_hash`, preflight, Critic plan review, rollback, `UNKNOWN_OUTCOME` reconciliation |
| Sandbox Executor Resource Remediation | COMPLETED | `/internal/remediation/execute`, `/rollback`, `/state` separated from `reset_scenario` (`rollback_sandbox_application_version` & `restart_sandbox_service_process` marked `BLOCKED`) |
| DB Migration, APIs & LangGraph Interrupt | COMPLETED | `0006_remediation_phase6`, 13 `/remediation*` endpoints, atomic `APPROVED -> CONSUMED`, LangGraph `interrupt`/`Command(resume=...)` |
| Frontend Remediation Center | COMPLETED | `InvestigationsPage.tsx` eligibility, plan hash, self-approval block, independent approve, execute, and post-check UI |
| Automated Tests & Live Validation | COMPLETED | Backend tests + `scripts/validate-remediation.py --mode test-provider` |
| Real LLM Validation (`--mode litellm`) | BLOCKED | `LLM_API_KEY` not configured; no paid external calls made |

## Phase 7: Verification Agent & Long-term Memory
| Deliverable | Status | Notes |
|---|---|---|
| Phase 6 Quality Gate | COMPLETED | Verified execution receipts, pre/post state, `reset_scenario` separation, and `INC-002` safe `BLOCKED` |
| ADR-0009, ADR-0010 & 10th Agent (`verification_agent`) | COMPLETED | `VerificationAgent` implementing `VerificationAgentInterface`, registered in `AgentRegistry` |
| Verification Domain (`backend/app/agent/verification/`) | COMPLETED | Criteria engine, workload comparability, sustained recovery, regression, recurrence, Critic review, human closure |
| Long-term Memory (`backend/app/memory/`) | COMPLETED | Episodic, Semantic, Procedural extraction, quality gates, sanitization, lexical + optional RRF hybrid retrieval |
| DB Migration, APIs, Supervisor Memory & Frontend | COMPLETED | `0007_verification_memory_phase7`, `/verification*` & `/memory*` APIs, `InvestigationsPage` Verification Center, `MemoryPage` (`/memory`) |
| Automated Tests & Live Validation | COMPLETED | Backend tests + `scripts/validate-verification.py` & `scripts/validate-memory.py` |
| Real LLM & Real Embedding Validation | BLOCKED | `LLM_API_KEY` not configured and `MEMORY_EMBEDDINGS_ENABLED=false`; semantic embeddings & autonomous LLM accuracy unverified |

## Phase 8: Multi-Agent Dashboard & Visualization
| Deliverable | Status | Notes |
|---|---|---|
| Phase 7 Quality Gate (`RecoveryAttribution`) | COMPLETED | Added `recovery_attribution` (`AGENT_REMEDIATED`, `HUMAN_REMEDIATED`, `EXTERNAL_RECOVERY`, `EVALUATOR_CLEANUP`, `RECOVERY_NOT_CONFIRMED`) & blocked memory promotion on cleanup/external outcomes |
| ADR-0011 & Dashboard Docs | COMPLETED | `docs/adr/0011-dashboard-and-visualization.md`, `docs/dashboard-architecture.md`, `docs/dashboard-metrics.md`, `docs/agent-studio.md` |
| Backend Dashboard & Graph APIs | COMPLETED | `backend/app/api/v1/dashboard.py`: `/dashboard/overview`, `/dashboard/agents`, `/dashboard/services`, `/dashboard/usage`, `/dashboard/search`, `/investigations/{id}/graph`, `/remediation/approvals`, `/observability/summary` |
| Frontend Shell, Theme & Visualization | COMPLETED | `@xyflow/react` `AgentGraphCanvas`, `recharts` analytics, Dark/Light `ThemeProvider`, grouped sidebar, global search, `useInvestigationStream` SSE hook, Agent Studio, Approvals Inbox, Services, Observability, Analytics |
| Automated Tests & Live Validation | COMPLETED | `test_dashboard_and_attribution.py`, `DashboardPage.test.tsx` (Vitest), `scripts/validate-dashboard.py` |
| Real LLM Validation (`--mode litellm`) | BLOCKED | `LLM_API_KEY` not configured; usage analytics honestly reports `UNAVAILABLE_NO_LLM_KEY` / `DETERMINISTIC_TEST_ONLY` |

## Phase 9: Multi-Agent Evaluation & Benchmark
| Deliverable | Status | Notes |
|---|---|---|
| Phase 8 Quality Gate | COMPLETED (Browser BLOCKED) | Backfilled 5 historical `VerificationRunRecord` rows with `AuditLog` entries; verified DB-vs-Dashboard counts match; Playwright/Chrome remote debugging `BLOCKED` |
| ADR-0012 & Evaluation Docs | COMPLETED | `docs/adr/0012-evaluation-and-benchmark-framework.md`, `docs/evaluation-architecture.md`, `docs/evaluation-dataset.md`, `docs/evaluation-metrics.md` |
| Isolated `evaluation/` Package | COMPLETED | 100-case `v1.0.0` dataset (9 families, 40/30/30 splits), ground-truth isolation, `E01`–`E06`, Single-Agent baseline, `TelemetryReplayProvider`, scoring engine, stats, artifact generator |
| Evaluation REST API & UI | COMPLETED | `backend/app/api/v1/evaluations.py` (`approver`/`admin` RBAC), `EvaluationPage.tsx` (`/evaluation`) |
| Automated Tests & Validation | COMPLETED | `test_evaluation_framework.py`, `EvaluationPage.test.tsx`, `scripts/run-benchmark.py`, `scripts/validate-evaluation.py` |
| Real LLM & Embedding Benchmarks | BLOCKED | `LLM_API_KEY` not configured & `MEMORY_EMBEDDINGS_ENABLED=false`; `REAL_LLM` fails closed with `BLOCKED` |

## Phase 10: Production Hardening, Deployment & Public Release (`v1.0.0-rc.1`)
| Deliverable | Status | Notes |
|---|---|---|
| Phase 9 Quality Gate | COMPLETED (Browser/LLM BLOCKED) | Verified 5/5 historical `VerificationRunRecord` provenance (`plan_id`, `CONSUMED`, independent approver, `SUCCEEDED`) |
| Config, Health Probes & Rate Limit | COMPLETED | `validate_production_safety()`, `/health/live` & `/health/ready`, HTTP `429` `RateLimiter` |
| Prod/Demo Compose & Reverse Proxy | COMPLETED | `compose.prod.yaml`, `compose.demo.yaml`, `infra/caddy/Caddyfile`, `.env.production.example`, `.env.demo.example`, `infra/prometheus/alerts.yml` |
| Backup/Restore & Deploy Scripts | COMPLETED | `backup-postgres.sh`, `restore-postgres.sh`, `verify-backup.sh` (verified local restore `66` incidents), `deploy.sh`, `rollback-release.sh` |
| Security & Performance Checks | COMPLETED | `npm audit` (`0` vulnerabilities), bounded load test (`80` reqs, `79.16 rps`, `p50=105.42ms`, `p95=311.52ms`, `0` errors) |
| Docs, Release Candidate & CI | COMPLETED | `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `ADR-0013`, `docs/deployment.md`, `docs/production-readiness.md`, `README.md` |
| Real LLM, Embeddings & Browser E2E | BLOCKED | `LLM_API_KEY` not configured; `MEMORY_EMBEDDINGS_ENABLED=false`; Playwright/Chrome DevTools unavailable locally |

## Phase 11: Antigravity & Codex Agent Runtime Integration
| Deliverable | Status | Notes |
|---|---|---|
| Official Runtime Capability Audit | COMPLETED | Verified **Antigravity IDE `1.107.0`** installed on Windows; `agy` CLI & `codex` CLI absent on PATH (`NOT_INSTALLED` / `UNSUPPORTED`) |
| ADR-0014 & Runtime Docs | COMPLETED | `docs/adr/0014-antigravity-and-codex-agent-runtimes.md`, `docs/ai-runtime-architecture.md`, `docs/antigravity-mcp-setup.md` |
| `AgentRuntime` Abstraction (`backend/app/agent/runtime/`) | COMPLETED | `DeterministicTestRuntime`, `LiteLLMRuntime`, `AntigravityInteractiveRuntime`, `AntigravityDelegatedRuntime`, `CodexAppServerRuntime`, `AgentRuntimeRegistry` |
| External Task Leases & MCP Task Tools | COMPLETED | `backend/app/agent/external_tasks/service.py`, `backend/app/api/v1/runtimes.py`, `backend/app/mcp/task_tools.py` (9 task tools + 20 read-only tools), evidence provenance check |
| Antigravity Skill & Windows Connector | COMPLETED | `.agent/skills/opspilot-investigator/SKILL.md`, `integrations/local-agent-connector/connector.py`, PowerShell setup/probe scripts |
| Frontend Runtime Settings & Waiting UX | COMPLETED | `SettingsPage.tsx` (probed runtime cards), `InvestigationsPage.tsx` (`WAITING_FOR_USER` Antigravity MCP banner) |
| Live Antigravity MCP Connectivity | COMPLETED | `scripts/validate-antigravity-integration.py` verified `/runtimes`, `tools/list` (29 MCP tools), and real `check_service_health` MCP call |
| Real Unattended Delegation & Codex E2E | BLOCKED / NOT_INSTALLED | Standalone `agy` CLI & `codex` CLI not installed on host PATH; `antigravity_interactive` is operational via Antigravity IDE |

## Phase 11.1: Autonomous Runtime & LangGraph Resume
| Deliverable | Status | Notes |
|---|---|---|
| Phase 11 Quality Gate (LangGraph Resume) | COMPLETED | `run_specialist_node` uses `langgraph.types.interrupt(...)` & `Command(resume=...)`; `submit_external_task_result` triggers resume through `RCA -> Critic -> COMPLETED` |
| Readiness States & Settings UI | COMPLETED | Added `INTERACTIVE_READY`, `AUTONOMOUS_READY`, `MCP_CONNECTED`, `AUTHENTICATION_REQUIRED`, `INSTALLED`, `autonomous_supported` |
| Unified Windows Startup Scripts | COMPLETED | `scripts/start-opspilot.ps1`, `scripts/stop-opspilot.ps1`, `scripts/status-opspilot.ps1` |
| Security & Resume Regression Tests | COMPLETED | `test_phase11_1_langgraph_resume_and_security.py` (dynamic interrupt/resume, cross-workspace, impersonation, stale version, lease expiry) |
| Real `INC-001` Antigravity Pilot | NOT_RUN | Awaiting user MCP connection & quota authorization; unattended `agy`/`codex` CLIs `NOT_INSTALLED` |

## Phase 12: Advanced Multi-Agent Optimization
| Deliverable | Status | Notes |
|---|---|---|
| ADR-0015 & Optimization Docs | COMPLETED | `docs/adr/0015-multi-agent-optimization.md`, `docs/multi-agent-optimization.md`, `docs/optimization-evaluation.md` |
| Optimization Core (`backend/app/agent/optimization/`) | COMPLETED | Complexity assessment, adaptive routing, DAG validation, task dedup, bounded `ToolResultCache`, context compression, early stopping, agent contributions |
| Optimization REST API & UI | COMPLETED | `/optimization/policy` (`approver`/`admin` RBAC, `safety_controls_locked=True`), `/investigations/{id}/optimization`, `SettingsPage.tsx` |
| `OPT-01`..`OPT-07` Deterministic Benchmark | COMPLETED | `validation` split (`34` cases): `-59.31%` specialists, `-88.77%` tool calls, `-29.59%` median context bytes (`Top-1`: `1.0` -> `0.8` trade-off documented) |
| Automated Tests & Live Validation | COMPLETED | `test_phase12_optimization.py`, `scripts/validate-optimization.py`, `scripts/benchmark-optimization.py` |
| Real-Model Optimization Benchmark | NOT_RUN / BLOCKED | `LLM_API_KEY` not configured; real Antigravity `INC-001` pilot awaiting user MCP connection & quota authorization |

## Phase 12.1: Adaptive Reasoning, Accuracy Recovery & Runtime Quality Gate
| Deliverable | Status | Notes |
|---|---|---|
| ADR-0016 & Error Analysis Docs | COMPLETED | `docs/adr/0016-adaptive-reasoning-and-accuracy-recovery.md`, `docs/adaptive-reasoning.md`, `docs/optimization-error-analysis.md` |
| Production LangGraph Wiring | COMPLETED | `supervisor_plan_node` & `validate_tasks_node` apply `OptimizationPolicy`, `assess_investigation_complexity`, `deduplicate_task_requests`, `build_validated_task_dag` |
| Adaptive Multi-Round Reasoning (`adaptive_reasoning.py`) | COMPLETED | `HypothesisGap`, `PlanRevisionRecord`, `rank_followup_by_information_gain()`, `assess_evidence_sufficiency_v2()` |
| Routing & Cache Isolation Fixes | COMPLETED | Removed false-positive DB triggers in `routing.py`; scoped `ToolResultCache` benchmark keys by `investigation_id` |
| `OPT-08`..`OPT-11` Accuracy Recovery | COMPLETED | `validation` (`34` cases): `OPT-11` recovered `Top-1=1.0` (`-59.3%` specialists, `-56.1%` tools, `-54.7%` context); held-out `test` (`26` cases): `Top-1=1.0` |
| Investigation Optimization Telemetry UI | COMPLETED | `api-client.ts` (`getInvestigationOptimization`), `InvestigationsPage.tsx` (complexity, sufficiency, DAG, skipped agents, provenance card) |
| Tests & Validation Gate | COMPLETED | `test_phase12_1_adaptive_reasoning.py`, `scripts/validate-adaptive-reasoning.py` |
| Real Antigravity Pilot (`INC-001`) | NOT_RUN | Awaiting user MCP client token & Google AI Pro quota authorization |

## Phase 13: Conversational AI Assistant, Proactive Monitoring & Unified Experience
| Deliverable | Status | Notes |
|---|---|---|
| Phase 12.1 Production Graph Quality Gate | COMPLETED | `graph.py` wired with `compute_adaptive_routing`, `assess_evidence_sufficiency_v2`, `rank_followup_by_information_gain` |
| ADR-0017 & Phase 13 Docs | COMPLETED | `docs/adr/0017-conversational-assistant-and-proactive-monitoring.md` + 8 Phase 13 docs + `README.md` |
| DB Migration (`0008_phase13_assistant_monitoring`) | COMPLETED | `conversations`, `conversation_messages`, `assistant_runs`, `assistant_events`, `monitoring_rules`, `monitoring_alerts`, `scheduled_jobs`, `scheduled_job_runs`, `notifications` |
| Conversational Assistant (`app/assistant/`) | COMPLETED | 19 intents (`DETERMINISTIC_ROUTER`), bounded context, smallest-workflow router, idempotency, ownership isolation, SSE `Last-Event-ID`, `WAITING_FOR_USER` MCP mode |
| Proactive Monitoring, Scheduler & Notifications | COMPLETED | Deterministic anomaly detection, alert deduplication, `NOTIFY_ONLY` default, distributed-locked scheduled jobs in worker, persistent notifications & reports |
| Frontend (`/assistant`, `/monitoring`, Bell) | COMPLETED | `AssistantPage.tsx`, `MonitoringPage.tsx`, `Layout.tsx` notification bell + unread count |
| Tests & Validation Scripts | COMPLETED | `test_phase13_assistant_monitoring.py`, `scripts/validate-phase13.py` (5 deterministic validators) |
| Real Antigravity Pilot & Playwright E2E | BLOCKED | `agy`/`codex` CLIs `NOT_INSTALLED`, `playwright` not installed; awaiting Antigravity MCP session + quota authorization |

## Phase 14: Real AI Runtime Validation, E2E Testing & Release Candidate (`v1.0.0-rc.2`)
| Deliverable | Status | Notes |
|---|---|---|
| Repository, Docker & Runtime Audit | COMPLETED | Live Docker Compose stack verified (`11` healthy containers); `Antigravity IDE 1.107.0` installed; `agy`/`codex` CLIs `NOT_INSTALLED` |
| Security & Reliability Regression Suite | COMPLETED | `test_phase14_security_and_reliability.py` (cross-workspace isolation, distributed scheduler lock, mandatory safety flags) |
| Release Docs, User Guide & Checklist | COMPLETED | `CHANGELOG.md` (`v1.0.0-rc.2`), `SECURITY.md`, `docs/user-guide.md`, `docs/real-runtime-validation.md`, `docs/final-evaluation-report.md`, `docs/security-validation-report.md`, `docs/release-checklist.md`, `docs/demo-script.md` |
| Real Antigravity `INC-001` Pilot & 5-Scenario Eval | BLOCKED | Awaiting user Antigravity MCP client connection & Google AI Pro quota authorization |
| Playwright Automated Browser E2E | BLOCKED | `playwright` not installed locally |
