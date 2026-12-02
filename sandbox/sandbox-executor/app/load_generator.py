"""Bounded asyncio + httpx load generator restricted to sandbox endpoints."""

import asyncio
import math
import random
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

import httpx

AllowedLoadTarget = Literal[
    "health",
    "list_orders",
    "customer_orders",
    "order_statistics",
    "create_order",
]

MAX_CONCURRENCY = 50
MAX_DURATION_SECONDS = 120
MAX_RPS = 200


@dataclass
class LoadTestRun:
    """Tracks execution and measured results of a single load test."""

    run_id: str
    target: AllowedLoadTarget
    concurrency: int
    rps: int
    duration_seconds: int
    timeout_seconds: float
    status: Literal["running", "completed", "cancelled", "failed"] = "running"
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    ended_at: str | None = None
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_count: int = 0
    status_codes: dict[str, int] = field(default_factory=dict)
    latencies_ms: list[float] = field(default_factory=list)
    error_message: str | None = None
    _task: asyncio.Task[None] | None = field(default=None, repr=False)

    def summary(self) -> dict[str, Any]:
        """Compute percentile summary from collected latency samples."""
        sorted_lats = sorted(self.latencies_ms)
        count = len(sorted_lats)

        def _pct(p: float) -> float:
            if count == 0:
                return 0.0
            idx = min(count - 1, max(0, math.ceil((p / 100.0) * count) - 1))
            return round(sorted_lats[idx], 2)

        avg_ms = round(sum(sorted_lats) / count, 2) if count else 0.0
        elapsed = max(0.001, float(self.duration_seconds))
        return {
            "run_id": self.run_id,
            "target": self.target,
            "status": self.status,
            "concurrency": self.concurrency,
            "rps": self.rps,
            "duration_seconds": self.duration_seconds,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "timeout_count": self.timeout_count,
            "status_codes": self.status_codes,
            "avg_latency_ms": avg_ms,
            "p50_latency_ms": _pct(50),
            "p95_latency_ms": _pct(95),
            "p99_latency_ms": _pct(99),
            "throughput_rps": round(self.total_requests / elapsed, 2),
            "error_message": self.error_message,
        }


async def _fetch_seed_ids(base_url: str) -> tuple[list[str], list[str]]:
    """Fetch valid customer and product IDs from orders-api-sandbox."""
    async with httpx.AsyncClient(base_url=base_url, timeout=5.0) as client:
        cust_resp = await client.get("/api/customers", params={"limit": 50})
        prod_resp = await client.get("/api/products", params={"limit": 50})
        customers = [item["id"] for item in cust_resp.json().get("items", [])]
        products = [item["id"] for item in prod_resp.json().get("items", [])]
        return customers, products


async def execute_load_test(
    run: LoadTestRun,
    *,
    orders_base_url: str,
    warmup_seconds: int = 1,
    seed: int = 42,
) -> None:
    """Execute bounded load test against allowlisted orders-api-sandbox endpoints."""
    rng = random.Random(seed)  # noqa: S311
    try:
        customer_ids, product_ids = await _fetch_seed_ids(orders_base_url)
        sem = asyncio.Semaphore(run.concurrency)
        interval = 1.0 / max(1, run.rps)

        async with httpx.AsyncClient(base_url=orders_base_url, timeout=run.timeout_seconds) as client:

            async def _one_request(*, record: bool) -> None:
                async with sem:
                    t0 = time.perf_counter()
                    code_str = "ERR"
                    is_timeout = False
                    try:
                        if run.target == "health":
                            resp = await client.get("/health")
                        elif run.target == "list_orders":
                            resp = await client.get("/api/orders", params={"limit": 20})
                        elif run.target == "customer_orders":
                            if not customer_ids:
                                resp = await client.get("/api/orders", params={"limit": 20})
                            else:
                                cid = rng.choice(customer_ids)
                                resp = await client.get(f"/api/orders/customer/{cid}")
                        elif run.target == "order_statistics":
                            resp = await client.get("/api/orders/statistics")
                        else:  # create_order
                            if not customer_ids or not product_ids:
                                resp = await client.get("/health")
                            else:
                                resp = await client.post(
                                    "/api/orders",
                                    json={
                                        "customer_id": rng.choice(customer_ids),
                                        "items": [
                                            {"product_id": rng.choice(product_ids), "quantity": 1}
                                        ],
                                    },
                                )
                        code_str = str(resp.status_code)
                    except httpx.TimeoutException:
                        code_str = "TIMEOUT"
                        is_timeout = True
                    except Exception:
                        code_str = "REQUEST_ERROR"

                    if record:
                        elapsed_ms = (time.perf_counter() - t0) * 1000.0
                        run.total_requests += 1
                        run.latencies_ms.append(elapsed_ms)
                        run.status_codes[code_str] = run.status_codes.get(code_str, 0) + 1
                        if is_timeout:
                            run.timeout_count += 1
                        if code_str.startswith("2"):
                            run.successful_requests += 1
                        else:
                            run.failed_requests += 1

            # Warm-up phase
            if warmup_seconds > 0:
                warm_end = time.monotonic() + min(warmup_seconds, 5)
                while time.monotonic() < warm_end:
                    await _one_request(record=False)

            # Measured phase
            end_at = time.monotonic() + run.duration_seconds
            pending: list[asyncio.Task[None]] = []
            while time.monotonic() < end_at:
                if run.status == "cancelled":
                    break
                pending.append(asyncio.create_task(_one_request(record=True)))
                await asyncio.sleep(interval)
                if len(pending) >= run.concurrency * 4:
                    done, rest = await asyncio.wait(
                        pending, return_when=asyncio.FIRST_COMPLETED
                    )
                    pending = list(rest)

            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

        if run.status == "running":
            run.status = "completed"
    except asyncio.CancelledError:
        run.status = "cancelled"
    except Exception as exc:
        run.status = "failed"
        run.error_message = type(exc).__name__
    finally:
        run.ended_at = datetime.now(UTC).isoformat()


def create_load_test_run(
    *,
    target: AllowedLoadTarget,
    concurrency: int,
    rps: int,
    duration_seconds: int,
    timeout_seconds: float,
) -> LoadTestRun:
    """Validate bounds and create a new LoadTestRun instance."""
    return LoadTestRun(
        run_id=str(uuid4()),
        target=target,
        concurrency=max(1, min(concurrency, MAX_CONCURRENCY)),
        rps=max(1, min(rps, MAX_RPS)),
        duration_seconds=max(1, min(duration_seconds, MAX_DURATION_SECONDS)),
        timeout_seconds=max(0.2, min(timeout_seconds, 15.0)),
    )
