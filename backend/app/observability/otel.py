"""OpenTelemetry tracing initialization."""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import Settings

_OTEL_CONFIGURED = False


def configure_opentelemetry(app: FastAPI, settings: Settings) -> None:
    """Configure OpenTelemetry TracerProvider and FastAPI instrumentation."""
    global _OTEL_CONFIGURED
    if not _OTEL_CONFIGURED:
        resource = Resource.create(
            {
                "service.name": settings.otel_service_name,
                "deployment.environment": settings.app_env,
            }
        )
        provider = TracerProvider(resource=resource)
        if settings.otel_exporter_otlp_endpoint:
            endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
            exporter = OTLPSpanExporter(endpoint=endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))

        trace.set_tracer_provider(provider)
        _OTEL_CONFIGURED = True

    FastAPIInstrumentor.instrument_app(app)


def get_current_trace_id() -> str:
    """Return active OpenTelemetry trace ID as hex, or empty string if inactive."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return ""
