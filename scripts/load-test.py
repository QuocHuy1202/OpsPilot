"""Bounded reproducible async HTTP load test against local OpsPilot API."""

import asyncio
import statistics
import time

import httpx

BASE_URL = "http://localhost:18000"


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "investigator@opspilot.local", "password": "DevInvestigator123!"},
        )
        login.raise_for_status()
        data = login.json()
        token = data["access_token"]
        ws_id = data["user"]["workspaces"][0]["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        endpoints = [
            "/health/ready",
            f"/api/v1/workspaces/{ws_id}/dashboard/overview?window=7d",
            f"/api/v1/workspaces/{ws_id}/dashboard/agents",
            f"/api/v1/workspaces/{ws_id}/incidents",
        ]

        latencies_ms: list[float] = []
        errors = 0
        total_requests = 80
        sem = asyncio.Semaphore(10)

        async def _hit(idx: int) -> None:
            nonlocal errors
            ep = endpoints[idx % len(endpoints)]
            async with sem:
                t0 = time.perf_counter()
                try:
                    resp = await client.get(ep, headers=headers)
                    if resp.status_code >= 400:
                        errors += 1
                except Exception:  # noqa: BLE001
                    errors += 1
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        t_start = time.perf_counter()
        await asyncio.gather(*[_hit(i) for i in range(total_requests)])
        total_s = time.perf_counter() - t_start

        ordered = sorted(latencies_ms)
        p50 = round(statistics.median(ordered), 2)
        p95 = round(ordered[int(0.95 * len(ordered)) - 1], 2)
        p99 = round(ordered[int(0.99 * len(ordered)) - 1], 2)
        rps = round(total_requests / total_s, 2)
        print(
            {
                "total_requests": total_requests,
                "concurrency": 10,
                "duration_s": round(total_s, 2),
                "throughput_rps": rps,
                "p50_ms": p50,
                "p95_ms": p95,
                "p99_ms": p99,
                "errors": errors,
            }
        )


if __name__ == "__main__":
    asyncio.run(main())
