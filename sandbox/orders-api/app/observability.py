"""Structured logging, Prometheus metrics, and OpenTelemetry for Orders API sandbox."""

import logging
import os
import re
import sys
from collections import deque
from datetime import UTC, datetime
from typing import Any

import psutil
import structlog
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from app.config import SandboxOrdersSettings

_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_LOG_BUFFER: deque[dict[str, Any]] = deque(maxlen=1000)
_OTEL_INITIALIZED = False
_PROCESS = psutil.Process(os.getpid())

ORDERS_HTTP_REQUESTS_TOTAL = Counter(
    "orders_http_requests_total",
    "Total HTTP requests to orders-api-sandbox",
    ["method", "endpoint", "status_code"],
)
ORDERS_HTTP_ERRORS_TOTAL = Counter(
    "orders_http_errors_total",
    "Total HTTP 4xx/5xx errors in orders-api-sandbox",
    ["method", "endpoint", "status_code"],
)
ORDERS_HTTP_DURATION_SECONDS = Histogram(
    "orders_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
ORDERS_DB_QUERY_DURATION_SECONDS = Histogram(
    "orders_db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
ORDERS_DB_POOL_CHECKED_OUT = Gauge(
    "orders_db_pool_checked_out",
    "Currently checked out sandbox DB connections",
)
ORDERS_DB_POOL_SIZE = Gauge(
    "orders_db_pool_size",
    "Configured sandbox DB pool capacity",
)
ORDERS_DB_POOL_TIMEOUTS_TOTAL = Counter(
    "orders_db_pool_timeouts_total",
    "Total DB connection pool acquisition timeouts",
)
ORDERS_DEPENDENCY_DURATION_SECONDS = Histogram(
    "orders_dependency_request_duration_seconds",
    "Downstream dependency call duration in seconds",
    ["dependency"],
)
ORDERS_DEPENDENCY_FAILURES_TOTAL = Counter(
    "orders_dependency_failures_total",
    "Downstream dependency failures",
    ["dependency", "reason"],
)
ORDERS_PROCESS_CPU_PERCENT = Gauge(
    "orders_process_cpu_percent",
    "Process CPU utilization percentage",
)
ORDERS_PROCESS_MEMORY_BYTES = Gauge(
    "orders_process_memory_bytes",
    "Process RSS memory usage in bytes",
)


def sanitize_log_text(text: str) -> str:
    """Redact credentials from log messages."""
    return _TOKEN_RE.sub(r"\1[REDACTED]", text)[:1000]


def append_log_entry(entry: dict[str, Any]) -> None:
    """Append structured log event to bounded ring buffer."""
    _LOG_BUFFER.append(entry)


def get_recent_logs(*, limit: int = 100, level: str | None = None) -> list[dict[str, Any]]:
    """Return bounded read-only slice of recent structured logs."""
    items = list(_LOG_BUFFER)
    if level:
        target = level.upper()
        items = [i for i in items if str(i.get("severity", "")).upper() == target]
    return items[-min(limit, 500) :]


def configure_orders_logging(log_level: str = "INFO") -> None:
    """Configure structlog JSON logging."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def configure_orders_otel(app: FastAPI, settings: SandboxOrdersSettings) -> None:
    """Configure OpenTelemetry tracing and HTTPX propagation."""
    global _OTEL_INITIALIZED
    if not _OTEL_INITIALIZED:
        resource = Resource.create({"service.name": settings.otel_service_name})
        provider = TracerProvider(resource=resource)
        if settings.otel_exporter_otlp_endpoint:
            endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
        HTTPXClientInstrumentor().instrument()
        _OTEL_INITIALIZED = True
    FastAPIInstrumentor.instrument_app(app)


def current_trace_id() -> str:
    """Return active OpenTelemetry trace ID or empty string."""
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return ""


def sample_process_metrics() -> None:
    """Refresh CPU and memory gauges."""
    try:
        ORDERS_PROCESS_CPU_PERCENT.set(_PROCESS.cpu_percent(interval=None))
        ORDERS_PROCESS_MEMORY_BYTES.set(_PROCESS.memory_info().rss)
    except Exception:
        pass


def render_metrics() -> tuple[bytes, str]:
    """Sample process metrics and render Prometheus exposition."""
    sample_process_metrics()
    return generate_latest(), CONTENT_TYPE_LATEST


def utc_iso() -> str:
    """Return ISO-8601 UTC timestamp."""
    return datetime.now(UTC).isoformat()
