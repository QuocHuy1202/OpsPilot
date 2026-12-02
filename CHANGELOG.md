# Changelog

## v1.0.0-rc.2 (Phases 11–14 Release Candidate)
### Added
- **Phases 11 & 11.1**: Task-level `AgentRuntime` abstraction (`antigravity_interactive`, `antigravity_delegated`, `codex_app_server`, `litellm`, `deterministic_test`), 9 MCP task orchestration tools (29 total MCP tools), durable `InvestigationTaskRecord` leases, and dynamic LangGraph `interrupt`/`Command(resume=...)`.
- **Phases 12 & 12.1**: Complexity assessment, adaptive specialist routing, task DAG validation & deduplication, bounded `ToolResultCache`, context compression, `adaptive_reasoning.py` (`rank_followup_by_information_gain`, `assess_evidence_sufficiency_v2`), production graph wiring, and `OPT-01`–`OPT-11` accuracy recovery (`100%` Top-1 on `validation` and held-out `test`).
- **Phase 13**: Conversational AI Assistant (`/assistant`, 19 intents, bounded context, SSE `Last-Event-ID`), Proactive Monitoring (`/monitoring`, deterministic anomaly detection, alert deduplication), Durable Scheduled Tasks, Persistent Notification Center, and Operational Reports (migration `0008_phase13_assistant_monitoring`).
- **Phase 14**: Release & security regression suite (`test_phase14_security_and_reliability.py`), live stack verification, user guide, demo script, and release checklist.

### Known Limitations & Blocked Gates
- **Real Antigravity `INC-001` Pilot & `REAL_LLM` Evaluation**: `BLOCKED` pending connected Antigravity IDE MCP session, `agy`/`codex` CLI installation, or configured `LLM_API_KEY` + explicit quota authorization.
- **Playwright Browser E2E**: `BLOCKED` (`playwright` not installed locally; live Chrome DevTools inspection used where available).

## v1.0.0-rc.1 (Phase 10 Release Candidate)
### Added
- **Phases 1–10**: FastAPI + PostgreSQL + Redis + React 19 foundation, 10 logical Agent roles, 20 read-only tools, RCA + Critic, Human-in-the-loop Remediation, Verification Agent, Operational Memory, Agent Studio, 100-case `evaluation/` dataset, and production hardening.
