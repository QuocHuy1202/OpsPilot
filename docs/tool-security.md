# Tool Security & Ground-Truth Isolation (Phase 3)

## 1. Defense-in-Depth Controls

- **Least-Privilege DB Role:** Database tools connect using `SANDBOX_READONLY_DATABASE_URL` (`sandbox_readonly` role with `default_transaction_read_only = on`, `statement_timeout = 5000`, `SELECT`-only on `customers`, `products`, `orders`, `order_items`).
- **No Arbitrary SQL / Shell / PromQL:** `explain_query` and `query_prometheus` accept only predefined template IDs; `git_provider` uses `subprocess.run(..., shell=False)` with validated revision regexes and `-c diff.external=`.
- **Path Traversal & SSRF Prevention:** `get_source_file` validates canonical paths inside `GIT_FIXTURE_PATH`, rejects symlinks, binaries, `.env`, and `evaluation` paths. `probe_endpoint` restricts targets to allowlisted sandbox services/paths with `follow_redirects=False`.
- **Output Redaction & Size Bounds:** `ToolExecutionGateway` redacts sensitive keys/patterns (`core/redaction.py`) and truncates outputs exceeding `max_output_bytes`.

## 2. Ground-Truth Isolation

Evaluation answers in `fixtures/evaluation/incident_scenarios.json` are inaccessible via REST tools, MCP tools, logs, Prometheus labels, and OTel traces.
