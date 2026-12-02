"""FastAPI application factory and observability middleware."""

import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import get_rate_limiter
from app.observability.metrics import (
    HTTP_ERRORS_TOTAL,
    HTTP_REQUEST_LATENCY_SECONDS,
    HTTP_REQUESTS_TOTAL,
    render_prometheus_metrics,
)
from app.observability.otel import configure_opentelemetry, get_current_trace_id


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    settings.validate_production_safety()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="OpsPilot API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    configure_opentelemetry(app, settings)
    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def correlation_and_metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        client_host = request.client.host if request.client else "unknown"
        path = request.url.path
        if path.endswith("/auth/login") and request.method == "POST":
            get_rate_limiter().check(
                scope="auth_login", key=client_host, limit=30, window_seconds=60
            )
        elif "/dashboard/search" in path:
            get_rate_limiter().check(
                scope="global_search", key=client_host, limit=60, window_seconds=60
            )
        elif "/evaluations/" in path:
            get_rate_limiter().check(
                scope="evaluations", key=client_host, limit=60, window_seconds=60
            )

        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        trace_id = get_current_trace_id()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, trace_id=trace_id)

        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start

        path = request.url.path
        status_str = str(response.status_code)
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=path,
            status_code=status_str,
        ).inc()
        HTTP_REQUEST_LATENCY_SECONDS.labels(method=request.method, path=path).observe(elapsed)
        if response.status_code >= 400:
            HTTP_ERRORS_TOTAL.labels(
                method=request.method,
                path=path,
                status_code=status_str,
            ).inc()

        response.headers["X-Request-ID"] = request_id
        return response

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        payload, content_type = render_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    app.include_router(health_router)
    app.include_router(api_v1_router)

    return app


app = create_app()
