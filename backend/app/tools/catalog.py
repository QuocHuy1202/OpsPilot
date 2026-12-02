"""Static registration of all Phase 3 read-only investigation tools."""

from functools import lru_cache

from app.tools.contracts import RetryPolicy, ToolDefinition
from app.tools.gateway import ToolExecutionGateway
from app.tools.providers.git_provider import (
    GitDiffInput,
    RecentCommitsInput,
    RecentDeploymentsInput,
    SourceFileInput,
    handle_get_git_diff,
    handle_get_recent_commits,
    handle_get_recent_deployments,
    handle_get_source_file,
)
from app.tools.providers.logging_provider import (
    GetErrorSummaryInput,
    GetServiceLogsInput,
    SearchLogsInput,
    handle_get_error_summary,
    handle_get_service_logs,
    handle_search_logs,
)
from app.tools.providers.postgres_provider import (
    EmptyInput,
    ExplainQueryInput,
    SlowQueriesInput,
    TableIndexesInput,
    handle_explain_query,
    handle_get_connection_pool_stats,
    handle_get_database_stats,
    handle_get_slow_queries,
    handle_get_table_indexes,
)
from app.tools.providers.prometheus_provider import (
    ApiMetricsInput,
    QueryPrometheusInput,
    ServiceMetricsInput,
    SystemMetricsInput,
    handle_get_api_metrics,
    handle_get_service_metrics,
    handle_get_system_metrics,
    handle_query_prometheus,
)
from app.tools.providers.service_provider import (
    ProbeEndpointInput,
    ServiceHealthInput,
    handle_check_service_health,
    handle_get_service_dependencies,
    handle_probe_endpoint,
)
from app.tools.providers.trace_provider import (
    RequestTraceInput,
    handle_get_request_trace,
)
from app.tools.registry import ToolRegistry

ALL_ROLES = ("viewer", "investigator", "approver", "admin")
INVESTIGATION_ROLES = ("investigator", "approver", "admin")


def build_tool_registry() -> ToolRegistry:
    """Create and populate the authoritative Phase 3 ToolRegistry."""
    registry = ToolRegistry()
    read_retry = RetryPolicy(max_retries=1, backoff_seconds=0.25)

    tools = [
        # --- Metrics (Prometheus) ---
        ToolDefinition(
            name="get_service_metrics",
            version="1.0.0",
            description=(
                "Retrieve service-level request count, error rate, p95 latency, and dependency "
                "failures from Prometheus. Use when assessing overall service health. "
                "Limitation: reflects scraped Prometheus intervals (15s)."
            ),
            category="metrics",
            input_schema=ServiceMetricsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=16384,
            supported_scopes=("workspace", "service"),
            handler=handle_get_service_metrics,
        ),
        ToolDefinition(
            name="get_api_metrics",
            version="1.0.0",
            description=(
                "Retrieve endpoint-level status code distribution and p50/p95/p99 latencies "
                "using normalized route templates. Use to isolate slow or failing endpoints."
            ),
            category="metrics",
            input_schema=ApiMetricsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace", "service"),
            handler=handle_get_api_metrics,
        ),
        ToolDefinition(
            name="get_system_metrics",
            version="1.0.0",
            description=(
                "Retrieve process-level CPU utilization and RSS memory usage for a sandbox service. "
                "Limitation: reports process-level metrics only, not host or container limits."
            ),
            category="metrics",
            input_schema=SystemMetricsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=16384,
            supported_scopes=("workspace", "service"),
            handler=handle_get_system_metrics,
        ),
        ToolDefinition(
            name="query_prometheus",
            version="1.0.0",
            description=(
                "Execute a template-restricted Prometheus range query for an approved metric name. "
                "Rejects arbitrary PromQL expressions and bounds lookback to <= 120 minutes."
            ),
            category="metrics",
            input_schema=QueryPrometheusInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace", "service"),
            handler=handle_query_prometheus,
        ),
        # --- Logging ---
        ToolDefinition(
            name="get_service_logs",
            version="1.0.0",
            description=(
                "Retrieve bounded, redacted structured JSON logs from a sandbox service filtered "
                "by level, request_id, or trace_id. Limitation: 1000-entry ring buffer."
            ),
            category="logging",
            input_schema=GetServiceLogsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace", "service"),
            handler=handle_get_service_logs,
        ),
        ToolDefinition(
            name="search_logs",
            version="1.0.0",
            description=(
                "Search sandbox structured logs using safe keyword, exception_type, http_status, "
                "or endpoint filters. Treats log content as untrusted data."
            ),
            category="logging",
            input_schema=SearchLogsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace", "service"),
            handler=handle_search_logs,
        ),
        ToolDefinition(
            name="get_error_summary",
            version="1.0.0",
            description=(
                "Deterministically aggregate HTTP 4xx/5xx error logs by exception type and "
                "endpoint with counts and timestamps. Limitation: bounded ring buffer."
            ),
            category="logging",
            input_schema=GetErrorSummaryInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace", "service"),
            handler=handle_get_error_summary,
        ),
        # --- Database (sandbox_readonly) ---
        ToolDefinition(
            name="get_database_stats",
            version="1.0.0",
            description=(
                "Retrieve cumulative PostgreSQL database size, cache hit ratio, active server "
                "connections, and table scan statistics using least-privilege read-only role."
            ),
            category="database",
            input_schema=EmptyInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=16384,
            supported_scopes=("workspace",),
            handler=handle_get_database_stats,
        ),
        ToolDefinition(
            name="get_slow_queries",
            version="1.0.0",
            description=(
                "Retrieve slow-query observations from pg_stat_statements if enabled, or fallback "
                "active query telemetry. Redacts literals and states data source explicitly."
            ),
            category="database",
            input_schema=SlowQueriesInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace",),
            handler=handle_get_slow_queries,
        ),
        ToolDefinition(
            name="get_connection_pool_stats",
            version="1.0.0",
            description=(
                "Retrieve application SQLAlchemy pool utilization and timeout counters alongside "
                "PostgreSQL server connection counts."
            ),
            category="database",
            input_schema=EmptyInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=16384,
            supported_scopes=("workspace", "service"),
            handler=handle_get_connection_pool_stats,
        ),
        ToolDefinition(
            name="get_table_indexes",
            version="1.0.0",
            description=(
                "Inspect PostgreSQL index definitions, validity, and scan counts for allowlisted "
                "sandbox tables (customers, products, orders, order_items)."
            ),
            category="database",
            input_schema=TableIndexesInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace",),
            handler=handle_get_table_indexes,
        ),
        ToolDefinition(
            name="explain_query",
            version="1.0.0",
            description=(
                "Inspect PostgreSQL EXPLAIN plan (ANALYZE optional) for predefined read-only query "
                "templates only. Rejects arbitrary SQL."
            ),
            category="database",
            input_schema=ExplainQueryInput,
            output_schema=None,
            required_permissions=INVESTIGATION_ROLES,
            timeout_seconds=10.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace",),
            handler=handle_explain_query,
        ),
        # --- Git & Deployments ---
        ToolDefinition(
            name="get_recent_commits",
            version="1.0.0",
            description=(
                "Retrieve recent Git commit history and changed file summaries from the mounted "
                "read-only local Git fixture repository."
            ),
            category="git",
            input_schema=RecentCommitsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace", "project"),
            handler=handle_get_recent_commits,
        ),
        ToolDefinition(
            name="get_git_diff",
            version="1.0.0",
            description=(
                "Retrieve actual Git diff between validated revisions in the read-only Git fixture "
                "repository. Rejects shell/argument injection and path traversal."
            ),
            category="git",
            input_schema=GitDiffInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace", "project"),
            handler=handle_get_git_diff,
        ),
        ToolDefinition(
            name="get_recent_deployments",
            version="1.0.0",
            description=(
                "Retrieve synthetic sandbox deployment event manifests (distinct from Git commit "
                "timestamps)."
            ),
            category="git",
            input_schema=RecentDeploymentsInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=5.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=16384,
            supported_scopes=("workspace", "service"),
            handler=handle_get_recent_deployments,
        ),
        ToolDefinition(
            name="get_source_file",
            version="1.0.0",
            description=(
                "Retrieve bounded source lines (<= 200 lines) from an approved path and revision "
                "in the read-only Git fixture repository."
            ),
            category="git",
            input_schema=SourceFileInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=8.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=24576,
            supported_scopes=("workspace", "project"),
            handler=handle_get_source_file,
        ),
        # --- Service Health & Probes ---
        ToolDefinition(
            name="check_service_health",
            version="1.0.0",
            description=(
                "Perform live HTTP /health and /ready checks against an authorized sandbox service."
            ),
            category="service",
            input_schema=ServiceHealthInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=6.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="read_probe",
            max_output_bytes=8192,
            supported_scopes=("workspace", "service"),
            handler=handle_check_service_health,
        ),
        ToolDefinition(
            name="get_service_dependencies",
            version="1.0.0",
            description=(
                "Retrieve configured dependencies for a sandbox service along with live health."
            ),
            category="service",
            input_schema=ServiceHealthInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=6.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="read_probe",
            max_output_bytes=8192,
            supported_scopes=("workspace", "service"),
            handler=handle_get_service_dependencies,
        ),
        ToolDefinition(
            name="probe_endpoint",
            version="1.0.0",
            description=(
                "Perform a bounded GET probe on an allowlisted sandbox endpoint without redirects."
            ),
            category="service",
            input_schema=ProbeEndpointInput,
            output_schema=None,
            required_permissions=INVESTIGATION_ROLES,
            timeout_seconds=6.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="read_probe",
            max_output_bytes=16384,
            supported_scopes=("workspace", "service"),
            handler=handle_probe_endpoint,
        ),
        # --- Distributed Tracing ---
        ToolDefinition(
            name="get_request_trace",
            version="1.0.0",
            description=(
                "Retrieve OpenTelemetry spans by trace_id or request_id from the bounded sandbox "
                "span buffer. Limitation: retains 500 most recent spans."
            ),
            category="tracing",
            input_schema=RequestTraceInput,
            output_schema=None,
            required_permissions=ALL_ROLES,
            timeout_seconds=6.0,
            retry_policy=read_retry,
            risk_class="read_only",
            side_effect_class="none",
            max_output_bytes=32768,
            supported_scopes=("workspace", "service"),
            handler=handle_get_request_trace,
        ),
    ]

    for tool in tools:
        registry.register(tool)
    return registry


@lru_cache(maxsize=1)
def get_tool_registry() -> ToolRegistry:
    """Return singleton ToolRegistry."""
    return build_tool_registry()


@lru_cache(maxsize=1)
def get_tool_gateway() -> ToolExecutionGateway:
    """Return singleton ToolExecutionGateway."""
    return ToolExecutionGateway(get_tool_registry())
