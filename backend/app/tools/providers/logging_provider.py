"""Structured logging provider and read-only log investigation tools."""

from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.redaction import redact_dict
from app.tools.contracts import (
    EvidenceRecord,
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    utc_now,
)


class GetServiceLogsInput(BaseModel):
    """Input for get_service_logs."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    level: Literal["INFO", "WARNING", "ERROR"] | None = None
    request_id: str | None = Field(default=None, max_length=64)
    trace_id: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=500)


class SearchLogsInput(BaseModel):
    """Input for search_logs (safe substring & field filters, no regex)."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    keyword: str | None = Field(default=None, min_length=1, max_length=64)
    exception_type: str | None = Field(default=None, max_length=64)
    http_status: int | None = Field(default=None, ge=100, le=599)
    endpoint: str | None = Field(default=None, max_length=128)
    request_id: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=50, ge=1, le=200)


class GetErrorSummaryInput(BaseModel):
    """Input for get_error_summary."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    limit: int = Field(default=200, ge=10, le=500)


async def _fetch_orders_logs(*, limit: int = 500, level: str | None = None) -> list[dict[str, Any]]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(
            base_url=settings.orders_api_sandbox_url, timeout=5.0
        ) as client:
            resp = await client.get(
                "/internal/logs",
                headers={"X-Sandbox-Token": settings.internal_sandbox_token},
                params={"limit": min(limit, 500), **({"level": level} if level else {})},
            )
            resp.raise_for_status()
            items: list[dict[str, Any]] = resp.json().get("items", [])
            return [redact_dict(item) for item in items]
    except httpx.TimeoutException as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="LOGS_TIMEOUT", message="Log retrieval timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="LOGS_UNAVAILABLE",
            message=f"Log provider unavailable: {type(exc).__name__}",
        ) from exc


async def handle_get_service_logs(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve bounded sanitized logs from orders-api-sandbox."""
    parsed = GetServiceLogsInput.model_validate(args)
    items = await _fetch_orders_logs(limit=500, level=parsed.level)

    if parsed.request_id:
        items = [i for i in items if i.get("request_id") == parsed.request_id]
    if parsed.trace_id:
        items = [i for i in items if i.get("trace_id") == parsed.trace_id]

    total = len(items)
    sliced = items[parsed.offset : parsed.offset + parsed.limit]
    obs = {
        "service_name": parsed.service_name,
        "total_matched": total,
        "logs": sliced,
    }
    ev = EvidenceRecord(
        evidence_id="ev_logs_orders",
        source_type="structured_logs",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.service_name,
        observation={"total_matched": total, "returned": len(sliced)},
        source_ref="orders-api-sandbox:/internal/logs",
        completeness="complete" if sliced else "empty",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="orders-api-sandbox-logs",
        warnings=["Logs are retained in a bounded 1000-entry ring buffer"],
        pagination={"total": total, "limit": parsed.limit, "offset": parsed.offset},
    )


async def handle_search_logs(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Search sanitized logs using bounded deterministic filters."""
    parsed = SearchLogsInput.model_validate(args)
    items = await _fetch_orders_logs(limit=500)

    filtered: list[dict[str, Any]] = []
    kw = parsed.keyword.lower() if parsed.keyword else None
    for item in items:
        if parsed.http_status is not None and item.get("status") != parsed.http_status:
            continue
        if parsed.endpoint and item.get("endpoint") != parsed.endpoint:
            continue
        if parsed.request_id and item.get("request_id") != parsed.request_id:
            continue
        if parsed.exception_type and item.get("exception_type") != parsed.exception_type:
            continue
        if kw and kw not in str(item).lower():
            continue
        filtered.append(item)

    sliced = filtered[-parsed.limit :]
    obs = {
        "service_name": parsed.service_name,
        "total_matched": len(filtered),
        "logs": sliced,
    }
    ev = EvidenceRecord(
        evidence_id="ev_logs_search",
        source_type="structured_logs",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.service_name,
        observation={"total_matched": len(filtered), "returned": len(sliced)},
        source_ref="orders-api-sandbox:/internal/logs",
        completeness="complete" if sliced else "empty",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="orders-api-sandbox-logs",
        warnings=["Logs are retained in a bounded 1000-entry ring buffer"],
    )


async def handle_get_error_summary(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Deterministically aggregate actual error logs (no LLM summary)."""
    parsed = GetErrorSummaryInput.model_validate(args)
    items = await _fetch_orders_logs(limit=parsed.limit)
    errors = [i for i in items if int(i.get("status", 200)) >= 400 or i.get("severity") == "ERROR"]

    groups: dict[str, dict[str, Any]] = {}
    for err in errors:
        exc_type = str(err.get("exception_type") or f"HTTP_{err.get('status')}")
        ep = str(err.get("endpoint") or "unknown")
        key = f"{exc_type}:{ep}"
        ts = str(err.get("timestamp", ""))
        if key not in groups:
            groups[key] = {
                "exception_type": exc_type,
                "endpoint": ep,
                "count": 0,
                "first_seen": ts,
                "last_seen": ts,
                "sample_request_id": err.get("request_id"),
                "sample_error": err.get("error"),
            }
        groups[key]["count"] += 1
        groups[key]["last_seen"] = ts

    summary_list = sorted(groups.values(), key=lambda g: g["count"], reverse=True)
    obs = {
        "service_name": parsed.service_name,
        "total_error_logs": len(errors),
        "groups": summary_list,
    }
    ev = EvidenceRecord(
        evidence_id="ev_logs_error_summary",
        source_type="structured_logs",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.service_name,
        observation={"total_error_logs": len(errors), "group_count": len(summary_list)},
        source_ref="orders-api-sandbox:/internal/logs",
        completeness="complete" if errors else "empty",
    )
    return ProviderOutput(
        data=obs,
        evidence=[ev],
        source="orders-api-sandbox-logs",
        warnings=["Aggregated deterministically from bounded 1000-entry ring buffer"],
    )
