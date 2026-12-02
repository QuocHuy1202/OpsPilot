# OpsPilot Portfolio Summary & Demo Script

## Overview
OpsPilot is a security-first, Hierarchical Multi-Agent AI Operations platform built with **FastAPI, LangGraph, PostgreSQL, Redis, React 19, TypeScript, `@xyflow/react`, and Recharts**.

## Verified Engineering Highlights
- **10-Agent LangGraph Orchestration**: Supervisor, 5 parallel specialists (`metrics`, `log`, `database`, `code`, `service`), `critic`, `root_cause`, `remediation`, and `verification` agents.
- **20 Read-Only Diagnostic Tools + MCP**: Policy-enforced `ToolExecutionGateway`, automatic secret redaction, evidence provenance (`EvidenceRecord`).
- **Human-in-the-Loop Remediation**: Canonical SHA-256 `plan_hash`, self-approval block, isolated `sandbox-executor`, rollback, and `RecoveryAttribution`.
- **Reproducible Evaluation (`evaluation/`)**: 100-case `v1.0.0` dataset across 9 families, Single-Agent baseline (`E01`), Multi-Agent ablations (`E02`–`E06`), strict ground-truth isolation.
- **Honest Blockers**: `REAL_LLM` and `REAL_EMBEDDINGS` remain `BLOCKED` pending API credentials; Playwright browser E2E remains `BLOCKED` locally.

## 5-Minute Demo Flow (`DETERMINISTIC_TEST` Mode)
1. Open Operations Overview (`/`) -> show live workspace metrics & recovery attribution.
2. Open Sandbox Lab (`/sandbox`) -> trigger an authorized fault scenario.
3. Open Investigations (`/investigations`) & Agent Studio (`/agent-studio`) -> watch `@xyflow/react` graph + SSE live updates.
4. Inspect RCA -> request Remediation Approval -> approve as independent `approver` (`/approvals`) -> execute & verify recovery.
5. Inspect Memory (`/memory`) and Evaluation (`/evaluation`).
