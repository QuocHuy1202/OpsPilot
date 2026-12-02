# ADR-0011: Multi-Agent Dashboard, Visualization, and Recovery Attribution

## Status
Accepted (Phase 8)

## Context
OpsPilot Phases 1–7 established a 10-agent Hierarchical LangGraph workflow, 20 read-only diagnostic tools, RCA, human-approved remediation, verification, and operational memory. Phase 8 requires a real-time, workspace-isolated operational dashboard and Multi-Agent visualization UI, while also resolving a Phase 7 quality-gate gap where recovery attribution did not explicitly distinguish agent-driven remediation from external recovery or evaluator cleanup.

## Decision
1. **Explicit Recovery Attribution (`RecoveryAttribution`)**: Added `recovery_attribution` (`AGENT_REMEDIATED`, `HUMAN_REMEDIATED`, `EXTERNAL_RECOVERY`, `EVALUATOR_CLEANUP`, `RECOVERY_NOT_CONFIRMED`) to `RecoveryAssessment`. Blocked or unexecuted remediations can never be attributed to `AGENT_REMEDIATED`, and `EVALUATOR_CLEANUP` / `EXTERNAL_RECOVERY` outcomes are blocked from `VERIFIED` semantic/procedural memory promotion.
2. **Backend Aggregation & Graph Snapshot APIs**: Added `backend/app/api/v1/dashboard.py` under `/api/v1/workspaces/{workspace_id}/` providing `/dashboard/overview`, `/dashboard/agents`, `/dashboard/services`, `/dashboard/usage`, `/dashboard/search`, `/investigations/{id}/graph`, `/remediation/approvals`, and `/observability/summary`.
3. **Frontend Visualization & Theme System**: Adopted `@xyflow/react` for interactive hierarchical Supervisor–Worker graphs (`AgentGraphCanvas`) and `recharts` for workspace metric charts, alongside a `localStorage`-persisted Dark/Light `ThemeProvider` and authenticated `fetch()`-based `useInvestigationStream` SSE hook (`Last-Event-ID`, no token in URL).

## Consequences
- Metrics on the Overview and Analytics pages accurately separate agent-remediated recoveries from blocked or cleanup outcomes.
- All dashboard endpoints enforce workspace RBAC and output redaction.
- Real LLM cost tracking remains labeled `UNAVAILABLE_NO_LLM_KEY` / `DETERMINISTIC_TEST_ONLY` until `LLM_API_KEY` is configured.
