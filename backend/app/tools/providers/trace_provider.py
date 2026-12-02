"""Distributed trace retrieval provider backed by bounded OTel span buffer."""

from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.contracts import (
    EvidenceRecord,
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    utc_now,
)


class RequestTraceInput(BaseModel):
    """Input for get_request_trace."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    trace_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=50, ge=1, le=200)


async def handle_get_request_trace(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve actual OpenTelemetry spans from orders-api-sandbox ring buffer."""
    parsed = RequestTraceInput.model_validate(args)
    settings = get_settings()
    params: dict[str, Any] = {"limit": parsed.limit}
    if parsed.trace_id:
        params["trace_id"] = parsed.trace_id
    if parsed.request_id:
        params["request_id"] = parsed.request_id

    try:
        async with httpx.AsyncClient(
            base_url=settings.orders_api_sandbox_url, timeout=5.0
        ) as client:
            resp = await client.get(
                "/internal/traces",
                headers={"X-Sandbox-Token": settings.internal_sandbox_token},
                params=params,
            )
            resp.raise_for_status()
            spans: list[dict[str, Any]] = resp.json().get("items", [])
    except httpx.TimeoutException as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="TRACE_TIMEOUT", message="Trace retrieval timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="TRACE_UNAVAILABLE",
            message=f"Trace provider unavailable: {type(exc).__name__}",
        ) from exc

    obs = {
        "service_name": parsed.service_name,
        "span_count": len(spans),
        "spans": spans,
    }
    ev = EvidenceRecord(
        evidence_id="ev_trace_orders",
        source_type="opentelemetry",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.trace_id or parsed.request_id or "recent",
        observation={"span_count": len(spans)},
        source_ref="orders-api-sandbox:/internal/traces",
        completeness="complete" if spans else "empty",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="orders-api-otel-ring-buffer",
        warnings=["Spans are retained in a bounded 500-span in-memory ring buffer (100% sampled)"],
    )
