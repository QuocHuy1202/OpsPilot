"""Phase 14 Security, Reliability, and Release Gate Regression Tests."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import ScheduledJobRecord
from app.monitoring.service import execute_scheduled_job


async def _login_headers(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_mandatory_release_safety_invariants() -> None:
    cfg = get_settings()
    assert cfg.allow_self_approval is False
    assert cfg.require_approval_for_mutations is True
    assert cfg.allow_production_mutations is False


@pytest.mark.asyncio
async def test_cross_workspace_isolation_for_assistant_monitoring_and_notifications(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, ctx = seeded_client
    other_ws = ctx["other_ws_id"]
    inv_headers = await _login_headers(
        client, ctx["investigator_email"], ctx["investigator_password"]
    )

    for method, url, body in (
        ("GET", f"/api/v1/workspaces/{other_ws}/assistant/conversations", None),
        ("GET", f"/api/v1/workspaces/{other_ws}/monitoring/rules", None),
        ("GET", f"/api/v1/workspaces/{other_ws}/monitoring/alerts", None),
        ("GET", f"/api/v1/workspaces/{other_ws}/scheduled-jobs", None),
        ("GET", f"/api/v1/workspaces/{other_ws}/notifications", None),
        ("GET", f"/api/v1/workspaces/{other_ws}/reports", None),
        (
            "POST",
            f"/api/v1/workspaces/{other_ws}/assistant/conversations",
            {"title": "Illegal Cross-WS"},
        ),
    ):
        resp = await client.request(method, url, headers=inv_headers, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {url}, got {resp.status_code}"


@pytest.mark.asyncio
async def test_scheduled_job_distributed_lock_prevents_concurrent_duplicate_execution(
    db_session: AsyncSession,
) -> None:
    now = datetime.now(UTC)
    job = ScheduledJobRecord(
        workspace_id=uuid4(),
        name="Locked Health Check",
        job_type="PERIODIC_HEALTH_CHECK",
        interval_seconds=300,
        enabled=True,
        next_run_at=now,
        lock_owner="worker-A",
        locked_until=now + timedelta(seconds=120),
        created_by=uuid4(),
    )
    res = await execute_scheduled_job(db_session, job=job, worker_id="worker-B")
    assert res is None
