# ADR-0003: Isolated Sandbox Executor Service

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Remediation actions (`restart_sandbox_service`, `apply_sandbox_migration`, `run_verification`) must execute safely in a local environment without mounting the host Docker socket, running privileged containers, or allowing arbitrary shell execution.

## Decision
- Deploy `sandbox-executor` as an independent internal service with:
  - Non-root user, CPU/memory limits, read-only root filesystem where feasible, no host Docker socket, and no privileged mode.
  - Network isolation: reachable only on an internal backend/sandbox network, separated from production or external internet.
  - A separate **sandbox database** (`sandbox-postgres` or isolated DB instance/cluster) completely isolated from the OpsPilot application database.
  - Strictly typed, allowlisted operations only (no arbitrary shell or unrestricted SQL).
  - Internal service-to-service authentication, Pydantic request validation, execution timeouts, `idempotency_key` enforcement, and audit logging.
  - Service restarts for `orders-api` sandbox performed via a restricted control endpoint or bounded process supervisor.
- Every mutation must re-verify approval status, `plan_hash`, expiry, and policy at the execution boundary, and must include verification and rollback strategies.

## Consequences
- **Positive:** Eliminates container-escape and host-compromise risks from Docker socket mounting; enforces defense-in-depth at the execution boundary.
- **Negative:** Requires maintaining explicit typed handlers in `sandbox-executor` for each supported remediation action.
