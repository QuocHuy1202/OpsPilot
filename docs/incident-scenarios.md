# Incident Scenarios & Validation Results (Phase 2)

## 1. Scenario Catalog

| ID | Category | Affected Service | Activation Mechanism | Reset Mechanism |
|---|---|---|---|---|
| `INC-001` | `database_index` | `orders-api-sandbox` | Drop `ix_orders_customer_id_created_at` | `CREATE INDEX IF NOT EXISTS ix_orders_customer_id_created_at` |
| `INC-002` | `application_regression` | `orders-api-sandbox` | Enable `KeyError` in `POST /api/orders` | Disable `code_regression_enabled` |
| `INC-003` | `connection_pool_exhaustion` | `orders-api-sandbox` | Hold 7 bounded pool connections | Release held connections |
| `INC-004` | `dependency_failure` | `inventory-service-sandbox` | Return HTTP `503` on `/health` & `/check` | Restore `mode=healthy` |
| `INC-005` | `cpu_bound_computation` | `orders-api-sandbox` | Bounded CPU checksum loop in `/statistics` | Disable `cpu_regression_enabled` |

## 2. Measured Validation Results (`scripts/validate-scenarios.py`)

Measured against `sandbox-postgres` seeded with `default` profile (`10,000` customers, `1,000` products, `100,000` orders, `299,706` order items):

| Scenario | Baseline p95 / Errors | Fault-State p95 / Errors | Recovery p95 / Errors | Status |
|---|---|---|---|---|
| `INC-001` | `5.22 ms` / `0` err | `9.62 ms` / `0` err | `5.22 ms` / `0` err | `PASSED` |
| `INC-002` | `191.30 ms` / `0` err | `3.59 ms` / `60` err (HTTP 500) | `49.61 ms` / `0` err | `PASSED` |
| `INC-003` | `703.45 ms` / `0` err | `1505.55 ms` / `72` err (HTTP 503) | `624.60 ms` / `0` err | `PASSED` |
| `INC-004` | `51.93 ms` / `0` err | `57.47 ms` / `60` err (HTTP 502) | `20.57 ms` / `0` err | `PASSED` |
| `INC-005` | `27.82 ms` / `0` err | `1508.66 ms` / `0` err | `19.25 ms` / `0` err | `PASSED` |
