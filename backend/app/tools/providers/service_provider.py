"""Service health, dependency, and SSRF-safe endpoint probe provider."""

import time
from typing import Literal

import httpx
from pydantic import BaseModel

from app.core.config import get_settings
from app.tools.contracts import (
    EvidenceRecord,
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    utc_now,
)

ALLOWED_PROBE_PATHS = frozenset(
    {
        "/health",
        "/ready",
        "/api/customers",
        "/api/products",
        "/api/orders",
        "/api/orders/statistics",
    }
)


class ServiceHealthInput(BaseModel):
    """Input for check_service_health and get_service_dependencies."""

    service_name: Literal["orders-api-sandbox", "inventory-service-sandbox"] = "orders-api-sandbox"


class ProbeEndpointInput(BaseModel):
    """Input for probe_endpoint (GET only, allowlisted paths only)."""

    service_name: Literal["orders-api-sandbox", "inventory-service-sandbox"] = "orders-api-sandbox"
    path: Literal[
        "/health",
        "/ready",
        "/api/customers",
        "/api/products",
        "/api/orders",
        "/api/orders/statistics",
    ] = "/health"


def _resolve_service_base(service_name: str) -> str:
    settings = get_settings()
    if service_name == "orders-api-sandbox":
        return settings.orders_api_sandbox_url
    if service_name == "inventory-service-sandbox":
        return settings.inventory_service_sandbox_url
    raise ProviderFailureError(
        status="FORBIDDEN", code="SERVICE_NOT_ALLOWED", message=f"Unknown service: {service_name}"
    )


async def _safe_get(base_url: str, path: str) -> tuple[int, float, str]:
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            base_url=base_url,
            timeout=3.0,
            follow_redirects=False,
        ) as client:
            resp = await client.get(path)
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            return resp.status_code, latency_ms, resp.text[:2048]
    except httpx.TimeoutException as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="HTTP_TIMEOUT", message=f"Request to {path} timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="SERVICE_UNAVAILABLE",
            message=f"Service unreachable: {type(exc).__name__}",
        ) from exc


async def handle_check_service_health(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Perform live health and readiness checks against an authorized sandbox service."""
    parsed = ServiceHealthInput.model_validate(args)
    base_url = _resolve_service_base(parsed.service_name)
    h_status, h_ms, _ = await _safe_get(base_url, "/health")

    ready_status: int | None = None
    ready_ms: float | None = None
    if parsed.service_name == "orders-api-sandbox":
        try:
            ready_status, ready_ms, _ = await _safe_get(base_url, "/ready")
        except ProviderFailureError:
            ready_status = 503

    obs = {
        "service_name": parsed.service_name,
        "health_http_status": h_status,
        "healthy": h_status == 200,
        "health_latency_ms": h_ms,
        "ready_http_status": ready_status,
        "ready_latency_ms": ready_ms,
        "observed_at": utc_now().isoformat(),
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_health_{parsed.service_name}",
        source_type="http_health",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.service_name,
        observation=obs,
        source_ref=f"{parsed.service_name}:/health",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="sandbox-http-health")


async def handle_get_service_dependencies(
    args: BaseModel, _ctx: ExecutionContext
) -> ProviderOutput:
    """Return configured dependencies and their live observed health."""
    parsed = ServiceHealthInput.model_validate(args)
    if parsed.service_name == "inventory-service-sandbox":
        obs = {
            "service_name": parsed.service_name,
            "configured_dependencies": [],
            "observed": [],
        }
        return ProviderOutput(data=obs, evidence=[], source="service-registry")

    inv_url = _resolve_service_base("inventory-service-sandbox")
    inv_obs: dict[str, object]
    try:
        inv_status, inv_ms, _ = await _safe_get(inv_url, "/health")
        inv_obs = {
            "dependency": "inventory-service-sandbox",
            "status": inv_status,
            "healthy": inv_status == 200,
            "latency_ms": inv_ms,
        }
    except ProviderFailureError as exc:
        inv_obs = {
            "dependency": "inventory-service-sandbox",
            "status": 503,
            "healthy": False,
            "error": exc.code,
        }

    dep_obs: dict[str, object] = {
        "service_name": parsed.service_name,
        "configured_dependencies": ["sandbox-postgres", "inventory-service-sandbox"],
        "observed": [inv_obs],
    }
    ev = EvidenceRecord(
        evidence_id="ev_deps_orders",
        source_type="service_registry",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.service_name,
        observation=dep_obs,
        source_ref="service-registry+health",
    )
    return ProviderOutput(data=dep_obs, evidence=[ev], source="service-registry")


async def handle_probe_endpoint(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Perform a bounded GET probe on an allowlisted sandbox endpoint."""
    parsed = ProbeEndpointInput.model_validate(args)
    if parsed.path not in ALLOWED_PROBE_PATHS:
        raise ProviderFailureError(
            status="FORBIDDEN", code="PATH_NOT_ALLOWED", message="Endpoint path not allowlisted"
        )
    base_url = _resolve_service_base(parsed.service_name)
    status_code, latency_ms, body_preview = await _safe_get(base_url, parsed.path)
    obs = {
        "service_name": parsed.service_name,
        "method": "GET",
        "path": parsed.path,
        "http_status": status_code,
        "latency_ms": latency_ms,
        "body_preview": body_preview[:512],
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_probe_{parsed.service_name}",
        source_type="http_probe",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        resource_id=parsed.path,
        observation={"http_status": status_code, "latency_ms": latency_ms},
        source_ref=f"{parsed.service_name}:{parsed.path}",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="sandbox-http-probe")
