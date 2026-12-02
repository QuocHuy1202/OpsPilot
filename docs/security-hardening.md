# OpsPilot Security Hardening & Operations Runbook

## Security Controls
- **Startup Validation**: `Settings.validate_production_safety()` fails closed in `staging`/`production` on placeholder secrets, wildcard CORS, or unsafe mutation flags.
- **Rate Limiting**: `backend/app/core/rate_limit.py` enforces HTTP `429` on `/auth/login`, `/dashboard/search`, and `/evaluations/*`.
- **Remediation Guardrails**: `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_PRODUCTION_MUTATIONS=false`, canonical `plan_hash` + TTL + atomic `APPROVED -> CONSUMED`.
- **AI Untrusted Input Boundary**: Logs, commits, files, traces, and retrieved memories are treated as untrusted data; tools execute exclusively via `ToolExecutionGateway` allowlists.
- **Dependency Audit**: `npm audit` reported `0` vulnerabilities across frontend dependencies.

## Operations Runbook
- **Health Probes**: `GET /health/live` (process liveness), `GET /health/ready` (PostgreSQL + Redis readiness).
- **Prometheus Alerts**: `infra/prometheus/alerts.yml` (`OpsPilotApiDown`, `OpsPilotHighHttpErrorRate`, `OpsPilotInvestigationFailureSpike`).
- **Rollback**: `./scripts/rollback-release.sh`.
