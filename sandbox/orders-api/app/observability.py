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
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter, SpanExportResult
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from app.config import SandboxOrdersSettings

_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_LOG_BUFFER: deque[dict[str, Any]] = deque(maxlen=1000)
_SPAN_BUFFER: deque[dict[str, Any]] = deque(maxlen=500)
_OTEL_INITIALIZED = False


class _BoundedRingSpanExporter(SpanExporter):
    """Exports sanitized OpenTelemetry spans into a bounded in-memory ring buffer."""

    def export(self, spans: Any) -> SpanExportResult:
        for span in spans:
            if not isinstance(span, ReadableSpan):
                continue
            ctx = span.context
            parent = span.parent
            attrs = {}
            for k, v in (span.attributes or {}).items():
                if any(s in k.lower() for s in ("auth", "token", "secret", "password", "key")):
                    attrs[k] = "[REDACTED]"
                else:
                    attrs[k] = str(v)[:256]
            duration_ms = 0.0
            if span.start_time and span.end_time:
                duration_ms = round((span.end_time - span.start_time) / 1_000_000.0, 2)
            _SPAN_BUFFER.append(
                {
                    "trace_id": format(ctx.trace_id, "032x") if ctx else "",
                    "span_id": format(ctx.span_id, "016x") if ctx else "",
                    "parent_span_id": format(parent.span_id, "016x") if parent else None,
                    "service_name": str(span.resource.attributes.get("service.name", "orders-api-sandbox")),
                    "operation_name": span.name,
                    "start_time_ns": span.start_time,
                    "duration_ms": duration_ms,
                    "status": span.status.status_code.name if span.status else "UNSET",
                    "attributes": attrs,
                }
            )
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


def get_recent_traces(
    *,
    trace_id: str | None = None,
    request_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return bounded read-only OpenTelemetry spans filtered by trace_id or request_id."""
    items = list(_SPAN_BUFFER)
    if trace_id:
        items = [s for s in items if s["trace_id"] == trace_id]
    if request_id:
        matching_traces = {
            s["trace_id"]
            for s in items
            if s["attributes"].get("http.request_id") == request_id
            or s["attributes"].get("request_id") == request_id
        }
        if matching_traces:
            items = [s for s in items if s["trace_id"] in matching_traces]
        else:
            items = []
    return items[-min(limit, 200) :]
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
        provider.add_span_processor(SimpleSpanProcessor(_BoundedRingSpanExporter()))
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
