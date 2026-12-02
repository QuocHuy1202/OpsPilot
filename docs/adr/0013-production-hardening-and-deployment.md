# ADR-0013: Production Hardening, Deployment Profiles, and Readiness Classification

## Status
Accepted (Phase 10)

## Context
Phases 1–9 delivered the full OpsPilot platform and evaluation framework. Phase 10 prepares OpsPilot for safe staging/public-demo/production deployment without overclaiming unexecuted real-LLM or cloud-scale validations.

## Decision
1. **Fail-Closed Startup Validation**: Added `Settings.validate_production_safety()` rejecting placeholder secrets (`CHANGE_ME`), short JWT keys, wildcard CORS, `ALLOW_SELF_APPROVAL=true`, or `ALLOW_PRODUCTION_MUTATIONS=true` in `staging` and `production`.
2. **Health Probes & Rate Limiting**: Added `/health/live` and `/health/ready` (checking PostgreSQL & Redis without failing on optional LLM key absence) plus HTTP `429` sliding-window rate limiting on login, search, and evaluation endpoints.
3. **Deployment Profiles & Reverse Proxy**: Added `compose.prod.yaml` (with `caddy:2.9-alpine` TLS/HTTPS + SSE `flush_interval -1`), `compose.demo.yaml`, `.env.production.example`, `.env.demo.example`, and Prometheus alert rules (`infra/prometheus/alerts.yml`).
4. **Backup/Restore & Readiness Levels**: Added `scripts/backup-postgres.sh`, `scripts/restore-postgres.sh`, `scripts/verify-backup.sh` and classified readiness honestly (`SANDBOX_DEMO_READY` / `PRODUCTION_DEPLOYMENT_READY` locally; `PRODUCTION_VALIDATED` requires real-LLM pilot, browser E2E, and external target deployment).
