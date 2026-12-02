# Agent Catalog & Tool Permissions (Phase 4)

Registered in `backend/app/agent/registry.py`:

| Agent ID | Role | Allowed Tools | Max Tools / LLM |
|---|---|---|---|
| `supervisor` | `supervisor` | None (orchestration only) | `0` / `8` |
| `metrics_agent` | `specialist` | `get_service_metrics`, `get_api_metrics`, `get_system_metrics`, `query_prometheus` | `4` / `4` |
| `log_agent` | `specialist` | `get_service_logs`, `search_logs`, `get_error_summary`, `get_request_trace` | `4` / `4` |
| `database_agent` | `specialist` | `get_database_stats`, `get_slow_queries`, `get_connection_pool_stats`, `get_table_indexes`, `explain_query` | `5` / `4` |
| `code_agent` | `specialist` | `get_recent_commits`, `get_git_diff`, `get_recent_deployments`, `get_source_file` | `4` / `4` |
| `service_agent` | `specialist` | `check_service_health`, `get_service_dependencies`, `probe_endpoint` | `3` / `3` |
| `critic_agent` | `critic` | None (reviews claims & evidence) | `0` / `3` |
