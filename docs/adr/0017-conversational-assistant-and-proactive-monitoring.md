# ADR-0017: Conversational AI Assistant, Proactive Monitoring & Unified Agent Experience

- Status: Accepted
- Date: 2026-12-02
- Authors: OpsPilot Engineering

## Context

OpsPilot v1.0.0-rc.1 (Phases 1–12.1) provides 10 logical Agent roles, LangGraph Supervisor–Worker orchestration, 20 read-only tools, 9 MCP orchestration tools, Antigravity Interactive MCP integration, human-approved remediation, and verified `OPT-11` adaptive reasoning (`100%` Top-1 on `validation` and held-out `test`). However, operators still had to interact through separate incident/investigation forms rather than a unified conversational Assistant with proactive monitoring, scheduled jobs, and persistent notifications.

## Decision

1. **Assistant Application Layer (`backend/app/assistant/`)**: Add a thin conversational orchestration layer above the existing Multi-Agent system rather than duplicating the Supervisor. Every request is routed to the smallest workflow (`DIRECT_RESPONSE`, `READ_ONLY_TOOL`, `DATABASE_DIAGNOSTIC`, `LANGGRAPH_INVESTIGATION`, `REMEDIATION_HANDOFF`, `MEMORY_LOOKUP`).
2. **Runtime-Aware Execution**: Preserve `deterministic_test`, `litellm`, `antigravity_interactive` (returning `WAITING_FOR_USER` with copyable MCP instruction), `antigravity_delegated`, and `codex_app_server` without ever silently switching runtimes or falling back to paid APIs.
3. **Deterministic Proactive Monitoring (`backend/app/monitoring/`)**: Evaluate monitoring rules deterministically (never calling Antigravity/LLM on every metric sample), treat missing telemetry as `TELEMETRY_UNAVAILABLE` (never healthy), deduplicate alerts by fingerprint, and default `auto_investigation_policy` to `NOTIFY_ONLY`.
4. **Durable Scheduler & Notification Center (`backend/app/notifications/`, `investigation_worker.py`)**: Run due scheduled jobs with `locked_until` + `idempotency_key` inside the existing worker loop and persist deduplicated workspace notifications.
5. **Security Invariants**: Preserve `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_PRODUCTION_MUTATIONS=false`, `REQUIRE_HUMAN_INCIDENT_CLOSURE=true`, and enforce private conversation ownership.

## Consequences

- Operators can start OpsPilot with `scripts/start-opspilot.ps1`, open `/assistant` or `/monitoring`, query services naturally, launch LangGraph investigations, and review notifications/approvals without compromising security or quota boundaries.
- Real Antigravity `INC-001` pilot remains `BLOCKED` until an authenticated Antigravity MCP session and Google AI Pro quota authorization are provided.
