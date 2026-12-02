"""Prometheus metrics and agent execution telemetry interfaces."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "opspilot_http_requests_total",
    "Total HTTP requests handled by OpsPilot API",
    ["method", "path", "status_code"],
)

HTTP_ERRORS_TOTAL = Counter(
    "opspilot_http_errors_total",
    "Total HTTP 4xx/5xx responses",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_LATENCY_SECONDS = Histogram(
    "opspilot_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

AGENT_RUNS_TOTAL = Counter(
    "opspilot_agent_runs_total",
    "Total agent investigation runs by terminal status",
    ["status"],
)

AGENT_TOKENS_TOTAL = Counter(
    "opspilot_agent_tokens_total",
    "Total LLM tokens consumed by agent runs",
    ["model"],
)

AGENT_COST_USD_TOTAL = Counter(
    "opspilot_agent_cost_usd_total",
    "Estimated LLM cost in USD across agent runs",
    ["model"],
)

TOOL_INVOCATIONS_TOTAL = Counter(
    "opspilot_tool_invocations_total",
    "Total tool invocations by tool name and terminal status",
    ["tool_name", "status"],
)

TOOL_DURATION_SECONDS = Histogram(
    "opspilot_tool_duration_seconds",
    "Tool execution duration in seconds",
    ["tool_name"],
)

TOOL_RETRIES_TOTAL = Counter(
    "opspilot_tool_retries_total",
    "Total transient retries performed by tool execution gateway",
    ["tool_name"],
)

TOOL_AUTH_FAILURES_TOTAL = Counter(
    "opspilot_tool_auth_failures_total",
    "Total tool authorization/policy rejections",
    ["tool_name", "reason"],
)

TOOL_BUDGET_REJECTIONS_TOTAL = Counter(
    "opspilot_tool_budget_rejections_total",
    "Total tool invocations rejected due to execution budget",
    ["tool_name"],
)

TOOL_TRUNCATIONS_TOTAL = Counter(
    "opspilot_tool_truncations_total",
    "Total tool outputs truncated due to size limits",
    ["tool_name"],
)

AGENT_INVOCATIONS_TOTAL = Counter(
    "opspilot_agent_invocations_total",
    "Total multi-agent invocations by agent_id",
    ["agent_id"],
)

AGENT_FAILURES_TOTAL = Counter(
    "opspilot_agent_failures_total",
    "Total specialist agent failures by agent_id",
    ["agent_id"],
)

AGENT_DURATION_SECONDS = Histogram(
    "opspilot_agent_duration_seconds",
    "Agent execution duration in seconds",
    ["agent_id"],
)

INVESTIGATION_RUNS_TOTAL = Counter(
    "opspilot_investigation_runs_total",
    "Total multi-agent investigations by terminal status",
    ["status"],
)

RCA_RUNS_TOTAL = Counter(
    "opspilot_rca_runs_total",
    "Total RCA executions by terminal rca_status",
    ["status"],
)

RCA_HYPOTHESES_TOTAL = Counter(
    "opspilot_rca_hypotheses_total",
    "Total RCA hypotheses generated",
)

RCA_FOLLOW_UPS_TOTAL = Counter(
    "opspilot_rca_follow_ups_total",
    "Total RCA follow-up investigation requests",
)

RCA_CONTRADICTIONS_TOTAL = Counter(
    "opspilot_rca_contradictions_total",
    "Total RCA contradictions detected",
)

RCA_CRITIC_REVIEWS_TOTAL = Counter(
    "opspilot_rca_critic_reviews_total",
    "Total RCA Critic reviews by verdict",
    ["verdict"],
)


def record_agent_execution_metrics(
    *,
    status: str,
    model: str,
    tokens_used: int,
    cost_usd: float,
) -> None:
    """Record Prometheus counters for an agent execution."""
    AGENT_RUNS_TOTAL.labels(status=status).inc()
    if tokens_used > 0:
        AGENT_TOKENS_TOTAL.labels(model=model or "unknown").inc(tokens_used)
    if cost_usd > 0:
        AGENT_COST_USD_TOTAL.labels(model=model or "unknown").inc(cost_usd)


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Serialize Prometheus metrics payload and content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
