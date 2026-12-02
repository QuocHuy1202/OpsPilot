# Remediation Action Catalog (Phase 6)

| Action ID | Target Resource | Min Risk | Reversible | Status | Notes |
|---|---|---|---|---|---|
| `restore_approved_index` | `postgres:orders` | `LOW` | Yes | Enabled | Creates `ix_orders_customer_id_created_at` with `statement_timeout=5000ms`, `lock_timeout=2000ms` |
| `recover_sandbox_connection_pool` | `sqlalchemy-pool` | `MEDIUM` | No | Enabled | Releases held DB connections in `orders-api-sandbox`; compensating action is load verification |
| `restore_sandbox_dependency` | `inventory-service-sandbox` | `MEDIUM` | Yes | Enabled | Restores `inventory-service-sandbox` to healthy mode and verifies `/health` |
| `restore_approved_application_implementation` | `orders-api-sandbox` | `MEDIUM` | Yes | Enabled | Switches `orders-api-sandbox` to prevalidated `optimized_v1` mode and verifies `/ready` |
| `rollback_sandbox_application_version` | `orders-api-sandbox` | `HIGH` | Yes | `BLOCKED` | Container image switching unavailable without orchestrator / Docker socket |
| `restart_sandbox_service_process` | `orders-api-sandbox` | `HIGH` | No | `BLOCKED` | Host Docker socket and privileged process control are forbidden in MVP |
