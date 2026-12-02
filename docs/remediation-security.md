# Remediation Security & Approval Boundaries

- **Mandatory Policy Flags:** `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_PRODUCTION_MUTATIONS=false`.
- **Separation from `reset_scenario`:** Remediation actions operate strictly on explicit resource state via `/internal/remediation/execute` and never invoke `reset_scenario` or access scenario IDs (`INC-001`..`INC-005`).
- **Plan Immutability:** Every plan is bound to a canonical SHA-256 `plan_hash`. Any change to actions, parameters, targets, risk, or expiry invalidates prior approvals.
- **TOCTOU & Concurrency Protection:** Approvals are claimed atomically (`APPROVED -> CONSUMED`), target resources are locked against concurrent active executions, and steps use stable `idempotency_key`s.
- **Unknown Outcome Safety:** Network/timeout failures during mutation transition to `UNKNOWN_OUTCOME` rather than blindly retrying.
