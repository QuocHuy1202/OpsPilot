# Registered Investigation Tool Catalog (Phase 3)

All 20 tools are classified `risk_class="read_only"` and registered in `backend/app/tools/catalog.py`:

| Tool | Category | Permissions | Data Source |
|---|---|---|---|
| `get_service_metrics` | `metrics` | `viewer`+ | Prometheus |
| `get_api_metrics` | `metrics` | `viewer`+ | Prometheus |
| `get_system_metrics` | `metrics` | `viewer`+ | Prometheus (`process_level`) |
| `query_prometheus` | `metrics` | `viewer`+ | Prometheus (template allowlist) |
| `get_service_logs` | `logging` | `viewer`+ | `orders-api-sandbox` ring buffer |
| `search_logs` | `logging` | `viewer`+ | `orders-api-sandbox` ring buffer |
| `get_error_summary` | `logging` | `viewer`+ | `orders-api-sandbox` ring buffer |
| `get_database_stats` | `database` | `viewer`+ | `sandbox-postgres` (`sandbox_readonly`) |
| `get_slow_queries` | `database` | `viewer`+ | `sandbox-postgres` (`sandbox_readonly`) |
| `get_connection_pool_stats` | `database` | `viewer`+ | `orders-api-sandbox` `/metrics` + `pg_stat_activity` |
| `get_table_indexes` | `database` | `viewer`+ | `sandbox-postgres` (`sandbox_readonly`) |
| `explain_query` | `database` | `investigator`+ | `sandbox-postgres` (`sandbox_readonly`, templates only) |
| `get_recent_commits` | `git` | `viewer`+ | Local read-only Git fixture |
| `get_git_diff` | `git` | `viewer`+ | Local read-only Git fixture |
| `get_recent_deployments` | `git` | `viewer`+ | `fixtures/deployments/deployments.json` |
| `get_source_file` | `git` | `viewer`+ | Local read-only Git fixture |
| `check_service_health` | `service` | `viewer`+ | Sandbox HTTP `/health`, `/ready` |
| `get_service_dependencies` | `service` | `viewer`+ | Service registry + `/health` |
| `probe_endpoint` | `service` | `investigator`+ | Allowlisted GET probe (no redirects) |
| `get_request_trace` | `tracing` | `viewer`+ | `orders-api-sandbox` OTel span ring buffer (500 spans) |
