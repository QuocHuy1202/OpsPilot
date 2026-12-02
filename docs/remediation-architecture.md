# Remediation Architecture (Phase 6)

## Overview
`remediation_agent` is the ninth registered agent in OpsPilot. It consumes an immutable `RootCauseReport`, evaluates deterministic RCA eligibility, generates and ranks candidate strategies (including non-execution alternatives), enforces deterministic risk floors, and builds an immutable, hash-bound `ExecutionPlan`.

## Workflow
1. **RCA Eligibility Gate** (`eligibility.py`): Blocks `INCONCLUSIVE`, unresolved `CRITICAL` contradictions, missing evidence, or `INSUFFICIENT_EVIDENCE` confidence; restricts `LOW` confidence to `RECOMMENDATION_ONLY`.
2. **Candidate Generation & Risk** (`planning.py`, `risk.py`): Generates allowlisted actions plus a `MONITOR_ONLY` / `ESCALATE` alternative. Policy minimum risk cannot be downgraded by an LLM.
3. **Preflight & Critic Review** (`preflight.py`, `validation.py`): Verifies workspace, sandbox environment, canonical `plan_hash`, expiry, and live executor reachability.
4. **Human Approval Interrupt** (`graph.py`, `remediation.py`): Pauses via LangGraph `interrupt(...)` or persists `PENDING` approval in `remediation_approvals`. Enforces `ALLOW_SELF_APPROVAL=false` and RBAC (`approver`/`admin`).
5. **Trusted Execution & Post-Checks** (`execution.py`, `sandbox-executor`): Atomically claims `APPROVED -> CONSUMED`, checks resource locks, executes via `X-Sandbox-Token`, handles timeouts as `UNKNOWN_OUTCOME`, and runs `run_post_execution_checks()` before emitting `VerificationHandoff` for Phase 7.
