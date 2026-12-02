# ADR-0004: Approval Policy and Separation of Duties

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Autonomous remediation carries high operational risk. Even in a local MVP, OpsPilot must demonstrate production-grade human-in-the-loop governance.

## Decision
- Set `ALLOW_SELF_APPROVAL=false` and `REQUIRE_APPROVAL_FOR_MUTATIONS=true` by default.
- Seed two development/testing accounts: `investigator` and `approver` (used strictly in development and testing).
- Enforce RBAC and separation of duties: the initiator/creator of an investigation or remediation plan cannot approve that plan.
- Bind every approval to an immutable `version` and `plan_hash` (SHA-256 of canonical plan payload) plus `expires_at`. Any modification to the remediation plan invalidates prior approvals (`409 Conflict` on stale/expired approval attempts).
- Block direct calls to `sandbox-executor` that lack a valid, server-verified approval record.

## Consequences
- **Positive:** Prevents self-approval, TOCTOU (time-of-check to time-of-use) plan tampering, and replay attacks.
- **Negative:** Local manual testing of remediation requires switching between the `investigator` and `approver` accounts.
