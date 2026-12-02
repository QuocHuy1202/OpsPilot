"""Prometheus metrics provider and read-only metrics tools."""

from datetime import timedelta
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

ALLOWED_SERVICES = frozenset({"orders-api-sandbox", "inventory-service-sandbox", "opspilot-api"})
ALLOWED_PROM_METRICS: dict[str, str] = {
    "orders_http_requests_total": "sum(rate(orders_http_requests_total[1m])) by (status_code)",
    "orders_http_errors_total": "sum(rate(orders_http_errors_total[1m])) by (endpoint, status_code)",
    "orders_http_request_duration_p95": (
        "histogram_quantile(0.95, sum(rate(orders_http_request_duration_seconds_bucket[1m])) by (le))"
    ),
    "orders_db_query_duration_p95": (
        "histogram_quantile(0.95, sum(rate(orders_db_query_duration_seconds_bucket[1m])) by (le, operation))"
    ),
    "orders_db_pool_checked_out": "orders_db_pool_checked_out",
    "orders_db_pool_timeouts_total": "orders_db_pool_timeouts_total",
    "orders_dependency_failures_total": "sum(orders_dependency_failures_total) by (dependency, reason)",
    "orders_process_cpu_percent": "orders_process_cpu_percent",
    "orders_process_memory_bytes": "orders_process_memory_bytes",
    "inventory_http_requests_total": "sum(inventory_http_requests_total) by (status_code)",
}


class ServiceMetricsInput(BaseModel):
    """Input for get_service_metrics."""

    service_name: Literal["orders-api-sandbox", "inventory-service-sandbox", "opspilot-api"] = (
        "orders-api-sandbox"
    )
    lookback_minutes: int = Field(default=15, ge=1, le=120)


class ApiMetricsInput(BaseModel):
    """Input for get_api_metrics."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    endpoint: str | None = Field(default=None, max_length=128)
    lookback_minutes: int = Field(default=15, ge=1, le=120)


class SystemMetricsInput(BaseModel):
    """Input for get_system_metrics."""

    service_name: Literal["orders-api-sandbox"] = "orders-api-sandbox"
    lookback_minutes: int = Field(default=15, ge=1, le=120)


class QueryPrometheusInput(BaseModel):
    """Template-restricted Prometheus query input."""

    metric_name: Literal[
        "orders_http_requests_total",
        "orders_http_errors_total",
        "orders_http_request_duration_p95",
        "orders_db_query_duration_p95",
        "orders_db_pool_checked_out",
        "orders_db_pool_timeouts_total",
        "orders_dependency_failures_total",
        "orders_process_cpu_percent",
        "orders_process_memory_bytes",
        "inventory_http_requests_total",
    ]
    lookback_minutes: int = Field(default=15, ge=1, le=120)
    step_seconds: int = Field(default=30, ge=15, le=300)


async def _prom_query(query: str) -> list[dict[str, Any]]:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(base_url=settings.prometheus_url, timeout=5.0) as client:
            resp = await client.get("/api/v1/query", params={"query": query})
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("status") != "success":
                raise ProviderFailureError(
                    status="UNAVAILABLE",
                    code="PROMETHEUS_QUERY_ERROR",
                    message="Prometheus returned non-success query status",
                )
            results: list[dict[str, Any]] = payload.get("data", {}).get("result", [])
            return results
    except ProviderFailureError:
        raise
    except httpx.TimeoutException as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="PROMETHEUS_TIMEOUT", message="Prometheus query timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="PROMETHEUS_UNAVAILABLE",
            message=f"Prometheus unavailable: {type(exc).__name__}",
        ) from exc


async def _prom_query_range(
    query: str, *, lookback_minutes: int, step_seconds: int
) -> list[dict[str, Any]]:
    settings = get_settings()
    now = utc_now()
    start = now - timedelta(minutes=lookback_minutes)
    try:
        async with httpx.AsyncClient(base_url=settings.prometheus_url, timeout=5.0) as client:
            resp = await client.get(
                "/api/v1/query_range",
                params={
                    "query": query,
                    "start": start.isoformat(),
                    "end": now.isoformat(),
                    "step": f"{step_seconds}s",
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            results: list[dict[str, Any]] = payload.get("data", {}).get("result", [])
            return results
    except httpx.TimeoutException as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="PROMETHEUS_TIMEOUT", message="Prometheus range query timed out"
        ) from exc
    except Exception as exc:
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="PROMETHEUS_UNAVAILABLE",
            message=f"Prometheus unavailable: {type(exc).__name__}",
        ) from exc


def _scalar_value(results: list[dict[str, Any]]) -> float | None:
    if not results:
        return None
    val = results[0].get("value", [None, None])[1]
    try:
        num = float(val)
        return None if num != num else round(num, 4)
    except (TypeError, ValueError):
        return None


async def handle_get_service_metrics(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve service-level request, error, latency, and availability metrics."""
    parsed = ServiceMetricsInput.model_validate(args)
    win = f"{parsed.lookback_minutes}m"
    if parsed.service_name == "orders-api-sandbox":
        total_q = f"sum(increase(orders_http_requests_total[{win}]))"
        err_q = f"sum(increase(orders_http_errors_total[{win}]))"
        p95_q = f"histogram_quantile(0.95, sum(rate(orders_http_request_duration_seconds_bucket[{win}])) by (le))"
        dep_q = f"sum(increase(orders_dependency_failures_total[{win}]))"
    elif parsed.service_name == "inventory-service-sandbox":
        total_q = f"sum(increase(inventory_http_requests_total[{win}]))"
        err_q = f'sum(increase(inventory_http_requests_total{{status_code=~"5.."}}[{win}]))'
        p95_q = "vector(0)"
        dep_q = "vector(0)"
    else:
        total_q = f"sum(increase(opspilot_http_requests_total[{win}]))"
        err_q = f"sum(increase(opspilot_http_errors_total[{win}]))"
        p95_q = f"histogram_quantile(0.95, sum(rate(opspilot_http_request_duration_seconds_bucket[{win}])) by (le))"
        dep_q = "vector(0)"

    up_res = await _prom_query(f'up{{job="{parsed.service_name}"}}')
    total_res = await _prom_query(total_q)
    err_res = await _prom_query(err_q)
    p95_res = await _prom_query(p95_q)
    dep_res = await _prom_query(dep_q)

    total_reqs = _scalar_value(total_res) or 0.0
    err_reqs = _scalar_value(err_res) or 0.0
    error_rate = round(err_reqs / total_reqs, 4) if total_reqs > 0 else 0.0
    p95_s = _scalar_value(p95_res)
    up_val = _scalar_value(up_res)

    obs = {
        "service_name": parsed.service_name,
        "lookback_minutes": parsed.lookback_minutes,
        "up": up_val == 1.0 if up_val is not None else None,
        "request_count": total_reqs,
        "error_count": err_reqs,
        "error_rate": error_rate,
        "p95_latency_ms": round(p95_s * 1000, 2) if p95_s is not None else None,
        "dependency_failures": _scalar_value(dep_res) or 0.0,
    }
    now = utc_now()
    ev = EvidenceRecord(
        evidence_id=f"ev_prom_svc_{parsed.service_name}",
        source_type="prometheus",
        source_service=parsed.service_name,
        collected_at=now,
        observed_time_range={"lookback_minutes": str(parsed.lookback_minutes)},
        resource_id=parsed.service_name,
        observation=obs,
        source_ref="prometheus:/api/v1/query",
        completeness="complete" if up_val is not None else "partial",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="prometheus")


async def handle_get_api_metrics(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve endpoint-level latency percentiles and status distribution."""
    parsed = ApiMetricsInput.model_validate(args)
    win = f"{parsed.lookback_minutes}m"
    ep_filter = f',endpoint="{parsed.endpoint}"' if parsed.endpoint else ""

    status_res = await _prom_query(
        f'sum(increase(orders_http_requests_total{{method=~".+"{ep_filter}}}[{win}])) by (endpoint, status_code)'
    )
    p50_res = await _prom_query(
        f'histogram_quantile(0.50, sum(rate(orders_http_request_duration_seconds_bucket{{method=~".+"{ep_filter}}}[{win}])) by (le))'
    )
    p95_res = await _prom_query(
        f'histogram_quantile(0.95, sum(rate(orders_http_request_duration_seconds_bucket{{method=~".+"{ep_filter}}}[{win}])) by (le))'
    )
    p99_res = await _prom_query(
        f'histogram_quantile(0.99, sum(rate(orders_http_request_duration_seconds_bucket{{method=~".+"{ep_filter}}}[{win}])) by (le))'
    )

    by_endpoint: dict[str, dict[str, float]] = {}
    total = 0.0
    errors = 0.0
    for row in status_res:
        metric = row.get("metric", {})
        ep = str(metric.get("endpoint", "unknown"))
        sc = str(metric.get("status_code", "unknown"))
        val = float(row.get("value", [0, 0])[1] or 0)
        by_endpoint.setdefault(ep, {})[sc] = round(val, 2)
        total += val
        if sc.startswith(("4", "5")):
            errors += val

    p50_s = _scalar_value(p50_res)
    p95_s = _scalar_value(p95_res)
    p99_s = _scalar_value(p99_res)
    obs = {
        "service_name": parsed.service_name,
        "endpoint_filter": parsed.endpoint,
        "total_requests": round(total, 2),
        "error_rate": round(errors / total, 4) if total > 0 else 0.0,
        "p50_latency_ms": round(p50_s * 1000, 2) if p50_s is not None else None,
        "p95_latency_ms": round(p95_s * 1000, 2) if p95_s is not None else None,
        "p99_latency_ms": round(p99_s * 1000, 2) if p99_s is not None else None,
        "by_endpoint_status": by_endpoint,
    }
    ev = EvidenceRecord(
        evidence_id="ev_prom_api_orders",
        source_type="prometheus",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        observed_time_range={"lookback_minutes": str(parsed.lookback_minutes)},
        resource_id=parsed.endpoint or "all_endpoints",
        observation=obs,
        source_ref="prometheus:/api/v1/query",
        completeness="complete" if status_res else "empty",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="prometheus")


async def handle_get_system_metrics(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve process-level CPU and memory metrics (explicitly labeled process-level)."""
    parsed = SystemMetricsInput.model_validate(args)
    cpu_res = await _prom_query("orders_process_cpu_percent")
    mem_res = await _prom_query("orders_process_memory_bytes")
    cpu = _scalar_value(cpu_res)
    mem_bytes = _scalar_value(mem_res)

    obs = {
        "scope": "process_level",
        "service_name": parsed.service_name,
        "process_cpu_percent": cpu,
        "process_memory_mb": round(mem_bytes / (1024 * 1024), 2) if mem_bytes is not None else None,
        "container_or_host_metrics_available": False,
    }
    ev = EvidenceRecord(
        evidence_id="ev_prom_sys_orders",
        source_type="prometheus",
        source_service=parsed.service_name,
        collected_at=utc_now(),
        observed_time_range={"lookback_minutes": str(parsed.lookback_minutes)},
        resource_id=parsed.service_name,
        observation=obs,
        source_ref="prometheus:orders_process_*",
        completeness="complete" if (cpu is not None or mem_bytes is not None) else "empty",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="prometheus")


async def handle_query_prometheus(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Execute a template-restricted Prometheus range query."""
    parsed = QueryPrometheusInput.model_validate(args)
    promql = ALLOWED_PROM_METRICS[parsed.metric_name]
    series = await _prom_query_range(
        promql,
        lookback_minutes=parsed.lookback_minutes,
        step_seconds=parsed.step_seconds,
    )
    bounded_series = [
        {"metric": s.get("metric", {}), "values": (s.get("values") or [])[-60:]}
        for s in series[:10]
    ]
    obs = {
        "metric_name": parsed.metric_name,
        "promql_template": promql,
        "series_count": len(bounded_series),
        "series": bounded_series,
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_prom_tpl_{parsed.metric_name}",
        source_type="prometheus",
        source_service="prometheus",
        collected_at=utc_now(),
        observed_time_range={"lookback_minutes": str(parsed.lookback_minutes)},
        resource_id=parsed.metric_name,
        observation={"series_count": len(bounded_series)},
        source_ref=f"prometheus:{parsed.metric_name}",
        completeness="complete" if bounded_series else "empty",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="prometheus")
