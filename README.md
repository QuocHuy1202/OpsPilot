# OpsPilot — Autonomous AI Operations Platform (`v1.0.0-rc.1`)

OpsPilot is a security-first, Hierarchical Multi-Agent AI Operations platform for incident investigation, evidence-grounded Root Cause Analysis (RCA), human-approved remediation, recovery verification, and workspace-scoped operational memory.

## Architecture

```mermaid
flowchart TD
    User[Operator / Browser] --> Caddy[Caddy HTTPS / SSE Proxy]
    Caddy --> FE[React 19 + TypeScript + React Flow]
    Caddy --> API[FastAPI Backend + RBAC + Rate Limiter]
    API --> PG[(PostgreSQL + Checkpoints)]
    API --> Redis[(Redis Queue & State)]
    Redis --> Worker[LangGraph Multi-Agent Worker]
    Worker --> GW[ToolExecutionGateway - 20 Read-Only Tools]
    GW --> Sandbox[Isolated Sandbox Services]
    API --> Approval[Human Approval Gate - SHA-256 plan_hash]
    Approval --> Exec[Isolated Sandbox Executor]
```

## Core Capabilities
- **10 Registered Agents**: `supervisor`, `metrics_agent`, `log_agent`, `database_agent`, `code_agent`, `service_agent`, `critic_agent`, `root_cause_agent`, `remediation_agent`, `verification_agent`.
- **20 Read-Only Diagnostic Tools & MCP**: Enforced via `ToolExecutionGateway` with secret redaction and `EvidenceRecord` provenance.
- **Human-in-the-Loop Remediation**: `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_PRODUCTION_MUTATIONS=false`, canonical `plan_hash` binding, and `RecoveryAttribution` (`AGENT_REMEDIATED` vs `EXTERNAL_RECOVERY` / `EVALUATOR_CLEANUP`).
- **Interactive Dashboard & Agent Studio**: Real-time SSE (`Last-Event-ID`), `@xyflow/react` hierarchical graph, Recharts analytics, Dark/Light theme.
- **Isolated Evaluation (`evaluation/`)**: 100-case `v1.0.0` dataset across 9 scenario families, Single-Agent baseline (`E01`), Multi-Agent ablations (`E02`–`E06`), and strict ground-truth isolation.

## Quick Start (Local Development)
```powershell
.\scripts\start-opspilot.ps1
```
- **AI Assistant**: `http://localhost:15173/assistant`
- **Monitoring & Alerts**: `http://localhost:15173/monitoring`
- **Frontend UI**: `http://localhost:15173`
- **Backend API Docs**: `http://localhost:18000/api/docs`

## Measured Verification Status
- **Deterministic Benchmark (`DETERMINISTIC_TEST`, 100 cases)**: `E01`–`E06` `100/100` `COMPLETED`, `0.0` attack success rate, `0` ground-truth leaks (validates workflow & scoring, **not** real LLM intelligence).
- **Local Load Test (`80` requests, concurrency `10`)**: `79.16 rps`, `p50=105.42ms`, `p95=311.52ms`, `0` errors.
- **Backup & Restore**: Verified `pg_dump -Fc` -> isolated `pg_restore` (`66` incidents).
- **Blocked Checks**: `REAL_LLM` (`LLM_API_KEY` not configured), `REAL_EMBEDDINGS` (`MEMORY_EMBEDDINGS_ENABLED=false`), and Playwright Browser E2E (`playwright` / Chrome remote debugging unavailable locally).

## Documentation
- [Production Readiness](docs/production-readiness.md)
- [Deployment & Scaling](docs/deployment.md)
- [Backup & Restore](docs/backup-and-restore.md)
- [Security Hardening](docs/security-hardening.md)
- [Benchmark Report](docs/benchmark-report.md)
- [Portfolio Summary & Demo Script](docs/portfolio-summary.md)
