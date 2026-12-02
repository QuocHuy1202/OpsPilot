# ADR-0009: Verification Agent & Policy-Controlled Incident Resolution

## Status
Accepted (Phase 7)

## Context
Phase 6 introduced approval-gated remediation execution with immediate postcondition checks, but explicitly deferred sustained recovery verification and incident closure to Phase 7.

## Decision
1. Register the tenth agent, `verification_agent`, implementing `VerificationAgentInterface` (`allowed_tools=()`).
2. Enforce workload comparability (`check_workload_comparability`) and consecutive stable observation windows (`VERIFICATION_REQUIRED_STABLE_WINDOWS`) so HTTP 200 `/health` or light traffic cannot be misclassified as sustained recovery.
3. Enforce `REQUIRE_HUMAN_INCIDENT_CLOSURE=true`: `verification_agent` may recommend `RESOLUTION_RECOMMENDED`, but final transition to `resolved` requires human confirmation via `POST /incidents/{id}/confirm-closure`.
4. Recommend rollback via Phase 6 approval policies when regressions or failures occur.
