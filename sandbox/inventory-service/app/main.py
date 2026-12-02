"""Minimal internal Inventory dependency service for INC-004 simulation."""

import asyncio
import hmac
import os
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Query, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

app = FastAPI(title="Inventory Service (Sandbox)", version="0.1.0")

INVENTORY_REQUESTS_TOTAL = Counter(
    "inventory_http_requests_total",
    "Total requests to inventory-service-sandbox",
    ["status_code"],
)


@dataclass
class DependencyFaultState:
    """Controlled failure mode for inventory-service-sandbox."""

    mode: Literal["healthy", "error_503", "timeout_delay"] = "healthy"
    delay_seconds: float = 3.0
    _expiry_task: asyncio.Task[None] | None = None

    async def set_mode(
        self,
        *,
        mode: Literal["healthy", "error_503", "timeout_delay"],
        delay_seconds: float = 3.0,
        ttl_seconds: int = 120,
    ) -> None:
        self.mode = mode
        self.delay_seconds = max(0.1, min(delay_seconds, 10.0))
        if self._expiry_task and not self._expiry_task.done():
            self._expiry_task.cancel()
        if mode != "healthy":
            self._expiry_task = asyncio.create_task(self._auto_reset(ttl_seconds))

    async def _auto_reset(self, ttl_seconds: int) -> None:
        try:
            await asyncio.sleep(max(10, min(ttl_seconds, 300)))
            self.mode = "healthy"
        except asyncio.CancelledError:
            return


FAULT_STATE = DependencyFaultState()


class DependencyFaultUpdate(BaseModel):
    """Internal fault configuration payload."""

    mode: Literal["healthy", "error_503", "timeout_delay"]
    delay_seconds: float = Field(default=3.0, ge=0.1, le=10.0)
    ttl_seconds: int = Field(default=120, ge=10, le=300)


def _verify_internal_token(x_sandbox_token: str | None) -> None:
    expected = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    if not expected or not x_sandbox_token or not hmac.compare_digest(x_sandbox_token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing internal sandbox token",
        )


@app.get("/health")
def health() -> Response:
    """Return 503 when failure mode is active, else 200 OK."""
    if FAULT_STATE.mode == "error_503":
        INVENTORY_REQUESTS_TOTAL.labels(status_code="503").inc()
        return Response(
            content='{"status":"unhealthy","service":"inventory-service-sandbox"}',
            status_code=503,
            media_type="application/json",
        )
    INVENTORY_REQUESTS_TOTAL.labels(status_code="200").inc()
    return Response(
        content='{"status":"ok","service":"inventory-service-sandbox"}',
        status_code=200,
        media_type="application/json",
    )


@app.get("/metrics")
def metrics() -> Response:
    """Expose Prometheus metrics."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/inventory/{product_id}/check")
async def check_inventory(
    product_id: UUID,
    quantity: int = Query(default=1, ge=1, le=50),
) -> dict[str, object]:
    """Check stock availability or simulate controlled dependency failure."""
    if FAULT_STATE.mode == "error_503":
        INVENTORY_REQUESTS_TOTAL.labels(status_code="503").inc()
        raise HTTPException(status_code=503, detail="Inventory backend unavailable")
    if FAULT_STATE.mode == "timeout_delay":
        await asyncio.sleep(FAULT_STATE.delay_seconds)
    INVENTORY_REQUESTS_TOTAL.labels(status_code="200").inc()
    return {
        "product_id": str(product_id),
        "requested_quantity": quantity,
        "available": True,
    }


@app.post("/internal/faults/state")
async def update_fault_state(
    payload: DependencyFaultUpdate,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, object]:
    """Update dependency fault mode (internal auth required)."""
    _verify_internal_token(x_sandbox_token)
    await FAULT_STATE.set_mode(
        mode=payload.mode,
        delay_seconds=payload.delay_seconds,
        ttl_seconds=payload.ttl_seconds,
    )
    return {"mode": FAULT_STATE.mode, "delay_seconds": FAULT_STATE.delay_seconds}
