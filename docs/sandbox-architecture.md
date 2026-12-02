# Sandbox Architecture (Phase 2)

## 1. Topology

```mermaid
flowchart LR
    UI["Frontend Sandbox Lab (:15173)"] -->|Bearer JWT| API["OpsPilot API (:18000)"]
    API -->|X-Sandbox-Token| Exec["Sandbox Executor (8002)"]
    Exec -->|Allowlisted DDL / EXPLAIN| SDB[("Sandbox PostgreSQL (orders_sandbox)")]
    Exec -->|Fault Toggle / Logs| Orders["Orders API Sandbox (8001)"]
    Exec -->|Fault Toggle| Inv["Inventory Service Sandbox (8003)"]
    Orders --> SDB
    Orders -->|HTTP + OTel Trace| Inv
    Orders --> OTel["OTel Collector (4318)"]
    Prom["Prometheus (9090)"] -->|Scrape /metrics| Orders
    Prom -->|Scrape /metrics| Inv
```

## 2. Isolation & Security Boundaries

- **Separate Databases:** `sandbox-postgres` (`orders_sandbox`) is on `sandbox_net` (`internal: true`) with separate credentials (`SANDBOX_DATABASE_URL`) and zero OpsPilot application tables.
- **No Host Docker Socket / No Shell:** `sandbox-executor` and `orders-api-sandbox` run as non-root users (`executor`, `sandboxuser`) without `/var/run/docker.sock` or arbitrary shell execution.
- **Approval-Gated Mutations:** Activating any scenario via `/api/v1/workspaces/{workspace_id}/sandbox/scenarios/{id}/activate` enforces `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_SELF_APPROVAL=false`, `plan_hash` verification, and `expires_at` expiry via `sandbox_approvals` and `audit_logs`.
- **Bounded Execution:** Scenarios have `max_duration_seconds` auto-reset TTLs; load tests are capped at `concurrency <= 50`, `rps <= 200`, `duration <= 120s` and restricted to `orders-api-sandbox` allowlisted endpoints.
