"""Unit and integration tests for Orders API sandbox."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import get_sandbox_db
from app.faults import FAULT_STATE
from app.main import create_orders_app
from app.models import SandboxBase
from app.seed import seed_sandbox_dataset


@pytest.fixture
async def orders_client() -> AsyncIterator[AsyncClient]:
    """Provide an AsyncClient wired to a seeded in-memory SQLite sandbox DB."""
    await FAULT_STATE.reset_all()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(SandboxBase.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as seed_session:
        counts = await seed_sandbox_dataset(seed_session, profile_name="small", seed=42)
        assert counts["customers"] == 500
        assert counts["orders"] == 5000

    app = create_orders_app()

    async def _override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session
            await session.commit()

    app.dependency_overrides[get_sandbox_db] = _override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://orders-test") as client:
        yield client

    await FAULT_STATE.reset_all()
    await engine.dispose()


async def test_orders_endpoints_and_metrics(orders_client: AsyncClient) -> None:
    """Verify customers, products, orders, customer lookup, statistics, and /metrics."""
    cust_resp = await orders_client.get("/api/customers?limit=5")
    assert cust_resp.status_code == 200
    customers = cust_resp.json()["items"]
    assert len(customers) == 5

    prod_resp = await orders_client.get("/api/products?limit=5")
    assert prod_resp.status_code == 200
    products = prod_resp.json()["items"]
    assert len(products) == 5

    by_cust = await orders_client.get(f"/api/orders/customer/{customers[0]['id']}")
    assert by_cust.status_code == 200

    stats = await orders_client.get("/api/orders/statistics")
    assert stats.status_code == 200
    assert stats.json()["total_orders"] == 5000
    assert stats.json()["computation_checksum"] is None

    metrics = await orders_client.get("/metrics")
    assert metrics.status_code == 200
    assert "orders_http_requests_total" in metrics.text
    assert "orders_db_query_duration_seconds" in metrics.text


async def test_inc002_and_inc005_fault_toggles(orders_client: AsyncClient) -> None:
    """Verify INC-002 regression raises 500 and INC-005 computes bounded checksum."""
    cust = (await orders_client.get("/api/customers?limit=1")).json()["items"][0]
    prod = (await orders_client.get("/api/products?limit=1")).json()["items"][0]

    # Internal fault endpoint requires valid X-Sandbox-Token
    unauth = await orders_client.get("/internal/faults/state")
    assert unauth.status_code == 403

    # Activate INC-002 code regression -> returns HTTP 500 and logs KeyError
    await FAULT_STATE.apply(code_regression_enabled=True, ttl_seconds=30)
    err_resp = await orders_client.post(
        "/api/orders",
        json={"customer_id": cust["id"], "items": [{"product_id": prod["id"], "quantity": 1}]},
    )
    assert err_resp.status_code == 500
    assert err_resp.json()["code"] == "INTERNAL_ERROR"

    await FAULT_STATE.reset_all()
    with patch(
        "app.main.httpx.AsyncClient.get",
        new=AsyncMock(return_value=Response(200, json={"available": True})),
    ):
        ok_resp = await orders_client.post(
            "/api/orders",
            json={"customer_id": cust["id"], "items": [{"product_id": prod["id"], "quantity": 1}]},
        )
    assert ok_resp.status_code == 201

    # Activate INC-005 bounded CPU work
    await FAULT_STATE.apply(cpu_regression_enabled=True, cpu_iterations=10_000, ttl_seconds=30)
    stats = await orders_client.get("/api/orders/statistics")
    assert stats.status_code == 200
    assert stats.json()["computation_checksum"] is not None
    await FAULT_STATE.reset_all()
