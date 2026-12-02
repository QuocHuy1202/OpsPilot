# ADR-0008: Remediation Agent & Approval-Gated Sandbox Execution

## Status
Accepted (Phase 6)

## Context
Phase 5 introduced evidence-grounded Root Cause Analysis (`root_cause_agent`) and the `RemediationHandoff` contract. Phase 6 introduces remediation planning and controlled sandbox execution without weakening human-in-the-loop authorization or enabling production mutations.

## Decision
1. Register a ninth agent, `remediation_agent`, implementing `RemediationAgentInterface` strictly as a planning agent (`allowed_tools=()`).
2. Enforce a deterministic **RCA Eligibility Gate** (`ELIGIBLE`, `RECOMMENDATION_ONLY`, `REQUIRES_MORE_EVIDENCE`, `BLOCKED`) before any executable plan can be constructed.
3. Maintain a centralized `RemediationActionRegistry` strictly separated from the 20 read-only investigation MCP tools; disable unsupported container/process actions (`rollback_sandbox_application_version`, `restart_sandbox_service_process`) as `BLOCKED` in MVP.
4. Bind every immutable `ExecutionPlan` with a canonical SHA-256 `plan_hash` and enforce `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, and `ALLOW_PRODUCTION_MUTATIONS=false`.
5. Separate resource-level remediation in `sandbox-executor` (`/internal/remediation/execute`) from evaluator `reset_scenario`.
6. Use atomic single-use approval claiming (`APPROVED -> CONSUMED`), resource locking, idempotency keys, and `UNKNOWN_OUTCOME` reconciliation on executor timeouts.
