# OpsPilot Production Readiness Classification

## Readiness Levels
- **DEVELOPMENT_READY**: Local Docker Compose, deterministic tests, migrations, and hot reload verified. (**ACHIEVED**)
- **SANDBOX_DEMO_READY**: All 5 sandbox scenarios, Multi-Agent RCA, approval-gated remediation, verification, memory, dashboard, and backup/restore verified locally. (**ACHIEVED**)
- **STAGING_READY**: `compose.prod.yaml`, Caddy TLS proxy, `/health/live` + `/health/ready`, rate limiting, and fail-closed config validation implemented. (**ACHIEVED**)
- **PRODUCTION_DEPLOYMENT_READY**: Reproducible deployment, backup/restore, rollback, and CI checks ready for authorized target host. (**ACHIEVED — local config & images**)
- **PRODUCTION_VALIDATED**: Requires live external deployment, real LLM pilot (`REAL_LLM`), real embedding validation, and Playwright browser E2E pass. (**BLOCKED / NOT_RUN**)
