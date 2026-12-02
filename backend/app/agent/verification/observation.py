"""Live sandbox observation collector for Phase 7 Verification."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.agent.verification.contracts import BaselineSnapshot
from app.core.config import get_settings


async def _prom_scalar(client: httpx.AsyncClient, prom_url: str, query: str) -> float:
    try:
        resp = await client.get(f"{prom_url}/api/v1/query", params={"query": query}, timeout=3.0)
        resp.raise_for_status()
        res = resp.json().get("data", {}).get("result", [])
        if res:
            return float(res[0]["value"][1])
    except Exception:
        return 0.0
    return 0.0


async def collect_live_verification_observation(
    *,
    period: str = "POST_REMEDIATION",
    window_seconds: int = 30,
) -> BaselineSnapshot:
    """Collect real read-only telemetry from Prometheus, sandbox services, and sandbox-executor."""
    cfg = get_settings()
    now = datetime.now(UTC)
    start = now - timedelta(seconds=window_seconds)
    limitations: list[str] = []
    ev_refs: list[str] = []

    async with httpx.AsyncClient(timeout=4.0) as client:
        req_count = int(
            await _prom_scalar(
                client,
                cfg.prometheus_url,
                'sum(increase(orders_http_requests_total{job="orders-api-sandbox"}[2m]))',
            )
        )
        err_count = await _prom_scalar(
            client,
            cfg.prometheus_url,
            'sum(increase(orders_http_requests_total{job="orders-api-sandbox",status=~"5.."}[2m]))',
        )
        p95_s = await _prom_scalar(
            client,
            cfg.prometheus_url,
            'histogram_quantile(0.95, sum(rate(orders_http_request_duration_seconds_bucket{job="orders-api-sandbox"}[1m])) by (le))',
        )
        cpu_pct = await _prom_scalar(
            client,
            cfg.prometheus_url,
            'orders_process_cpu_percent{job="orders-api-sandbox"}',
        )
        pool_util = await _prom_scalar(
            client,
            cfg.prometheus_url,
            'orders_db_pool_checked_out{job="orders-api-sandbox"} / clamp_min(orders_db_pool_size{job="orders-api-sandbox"}, 1)',
        )
        ev_refs.append("ev_verify_prom")

        orders_healthy = False
        orders_ready = False
        inventory_healthy = False
        index_valid = False
        try:
            r_h = await client.get(f"{cfg.orders_api_sandbox_url}/health")
            orders_healthy = r_h.status_code == 200
            r_r = await client.get(f"{cfg.orders_api_sandbox_url}/ready")
            orders_ready = r_r.status_code == 200
            ev_refs.append("ev_verify_orders_health")
        except Exception:
            limitations.append("orders-api-sandbox health probe failed")

        try:
            r_inv = await client.get(f"{cfg.inventory_service_sandbox_url}/health")
            inventory_healthy = r_inv.status_code == 200
            ev_refs.append("ev_verify_inventory_health")
        except Exception:
            limitations.append("inventory-service-sandbox health probe failed")

        try:
            r_st = await client.get(
                f"{cfg.sandbox_executor_url}/internal/remediation/state",
                headers={"X-Sandbox-Token": cfg.internal_sandbox_token},
            )
            if r_st.status_code == 200:
                st_data: dict[str, Any] = r_st.json()
                index_valid = bool(st_data.get("index_ix_orders_customer_id_created_at_valid"))
                ev_refs.append("ev_verify_executor_state")
        except Exception:
            limitations.append("sandbox-executor state probe failed")

    err_rate = round(err_count / max(1, req_count), 4) if req_count > 0 else 0.0
    p95_ms = round(p95_s * 1000.0, 2) if p95_s > 0 else 0.0

    return BaselineSnapshot(
        period=period,
        start_time_utc=start,
        end_time_utc=now,
        collected_at_utc=now,
        service_name="orders-api-sandbox",
        request_count=req_count,
        request_rate_rps=round(req_count / max(1, window_seconds), 2),
        error_rate=err_rate,
        p95_latency_ms=p95_ms,
        pool_utilization=round(pool_util, 3),
        cpu_percent=round(cpu_pct, 2),
        orders_healthy=orders_healthy,
        orders_ready=orders_ready,
        inventory_healthy=inventory_healthy,
        index_valid=index_valid,
        sample_count=req_count,
        evidence_refs=ev_refs,
        completeness="complete" if not limitations else "partial",
        limitations=limitations,
    )
