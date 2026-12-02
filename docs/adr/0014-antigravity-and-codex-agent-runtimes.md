# ADR-0014: Antigravity & Codex Task-Level Agent Runtime Integration

## Status
Accepted (Phase 11)

## Context
Users with a **Google AI Pro** subscription and **Google Antigravity IDE** on Windows want to run AI-assisted incident investigations without purchasing a separate `LLM_API_KEY`, while preserving OpsPilot's 10-agent LangGraph architecture, RBAC, evidence provenance, and human-approved remediation boundaries.

## Decision
1. **Task-Level `AgentRuntime` Abstraction**: Introduced `backend/app/agent/runtime/` (`DeterministicTestRuntime`, `LiteLLMRuntime`, `AntigravityInteractiveRuntime`, `AntigravityDelegatedRuntime`, `CodexAppServerRuntime`) instead of wrapping subscription apps as raw chat completion proxies.
2. **Primary Integration (`antigravity_interactive`)**: Reuses OpsPilot's authenticated Streamable HTTP MCP server (`POST /api/v1/workspaces/{id}/mcp`) extended with 9 task orchestration tools (`backend/app/mcp/task_tools.py`) and the project-local skill `.agent/skills/opspilot-investigator/SKILL.md`.
3. **Delegated & Optional Codex Runtimes**: `antigravity_delegated` and `codex_app_server` probe local CLI availability dynamically (`NOT_INSTALLED` / `UNSUPPORTED` when absent on PATH) and never fabricate `READY` or silently fall back.
4. **Durable External Task Leases**: Implemented atomic task claims, lease expiration, `task_version` checks, and server-side `evidence_refs` provenance validation (`backend/app/agent/external_tasks/service.py`).
