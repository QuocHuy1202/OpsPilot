# Changelog

## v1.0.0-rc.1 (Phase 10 Release Candidate)
### Added
- **Phases 1–3**: FastAPI + PostgreSQL + Redis + React 19 foundation, 5 sandbox incident scenarios, 20 read-only diagnostic tools, MCP integration.
- **Phases 4–5**: Hierarchical Multi-Agent Supervisor–Worker LangGraph orchestration, parallel specialists, evidence-grounded Root Cause Analysis (`RCAAgent`), Critic review, and follow-up loops.
- **Phases 6–7**: Human-in-the-loop Remediation (`plan_hash` binding, self-approval block, isolated sandbox executor, rollback), Verification Agent (`RecoveryAttribution`), and Workspace Operational Memory.
- **Phases 8–9**: Operations Dashboard, `@xyflow/react` Agent Studio, SSE `useInvestigationStream`, Dark/Light theme, isolated `evaluation/` package (100-case `v1.0.0` dataset, `E01`–`E06`, `/evaluation` dashboard).
- **Phase 10**: Fail-closed `validate_production_safety()`, `/health/live` & `/health/ready`, sliding-window rate limiter, `compose.prod.yaml`, `compose.demo.yaml`, Caddy HTTPS/SSE proxy, backup/restore/deploy scripts, and operational runbooks.

### Known Limitations
- `REAL_LLM` and `REAL_EMBEDDINGS` validation remain `BLOCKED` pending configured API credentials and explicit cost authorization.
- Managed browser E2E inspection (`playwright` / Chrome DevTools) remains `BLOCKED` in the current local environment.
