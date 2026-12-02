"""Minimal Orders API sandbox service for Phase 1."""

import os

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

app = FastAPI(title="Orders API (Sandbox)", version="0.1.0")

REQUEST_COUNT = Counter("orders_sandbox_requests_total", "Total requests to sandbox orders-api")


@app.get("/health")
def health() -> dict[str, str]:
    """Return service health and confirm sandbox DB isolation."""
    REQUEST_COUNT.inc()
    return {
        "status": "ok",
        "service": "orders-api-sandbox",
        "db_configured": str(bool(os.getenv("SANDBOX_DATABASE_URL"))).lower(),
    }


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
