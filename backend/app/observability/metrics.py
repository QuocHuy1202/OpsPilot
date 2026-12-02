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
