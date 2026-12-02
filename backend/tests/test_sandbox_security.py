"""Security, RBAC, approval-gate, and ground-truth isolation tests for Sandbox Lab."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SandboxApproval


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


async def test_sandbox_rbac_and_self_approval_blocked(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Enforce separation of duties (ALLOW_SELF_APPROVAL=false) and RBAC."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    app_token = await _login(client, ctx["approver_email"], ctx["approver_password"])

    inv_headers = {"Authorization": f"Bearer {inv_token}"}
    app_headers = {"Authorization": f"Bearer {app_token}"}
    ws_id = ctx["primary_ws_id"]
    other_ws_id = ctx["other_ws_id"]

    # Cross-workspace access must fail closed
    cross = await client.get(
        f"/api/v1/workspaces/{other_ws_id}/sandbox/scenarios",
        headers=inv_headers,
    )
    assert cross.status_code == 403

    # Approver cannot request activation (requires investigator/admin)
    req_forbidden = await client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/INC-001/request-activation",
        headers=app_headers,
        json={"duration_seconds": 60},
    )
    assert req_forbidden.status_code == 403

    # Investigator requests activation -> 201 pending approval
    req_ok = await client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/INC-001/request-activation",
        headers=inv_headers,
        json={"duration_seconds": 60},
    )
    assert req_ok.status_code == 201
    approval = req_ok.json()
    assert approval["status"] == "pending"

    # Investigator cannot approve/activate (role is investigator, not approver)
    act_forbidden = await client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/INC-001/activate",
        headers=inv_headers,
        json={
            "approval_id": approval["id"],
            "plan_hash": approval["plan_hash"],
            "duration_seconds": 60,
        },
    )
    assert act_forbidden.status_code == 403

    # Plan hash mismatch returns 409 Conflict
    hash_mismatch = await client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/INC-001/activate",
        headers=app_headers,
        json={
            "approval_id": approval["id"],
            "plan_hash": "0" * 64,
            "duration_seconds": 60,
        },
    )
    assert hash_mismatch.status_code == 409

    # Valid approver with matching hash succeeds (executor mocked)
    with patch(
        "app.services.sandbox_service._executor_request",
        new=AsyncMock(
            return_value={
                "lifecycle": "ACTIVE",
                "active_scenario_id": "INC-001",
                "activated_at": "2026-12-02T00:00:00Z",
                "expires_at": "2026-12-02T00:01:00Z",
                "last_error": None,
                "orders_api_health": "ok",
                "inventory_service_health": "ok",
            }
        ),
    ):
        act_ok = await client.post(
            f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/INC-001/activate",
            headers=app_headers,
            json={
                "approval_id": approval["id"],
                "plan_hash": approval["plan_hash"],
                "duration_seconds": 60,
            },
        )
    assert act_ok.status_code == 200
    assert act_ok.json()["active_scenario_id"] == "INC-001"


async def test_expired_approval_rejected(
    seeded_client: tuple[AsyncClient, dict[str, str]],
    db_session: AsyncSession,
) -> None:
    """Expired sandbox approval must fail with 409 Conflict."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    app_token = await _login(client, ctx["approver_email"], ctx["approver_password"])

    req = await client.post(
        f"/api/v1/workspaces/{ctx['primary_ws_id']}/sandbox/scenarios/INC-002/request-activation",
        headers={"Authorization": f"Bearer {inv_token}"},
        json={"duration_seconds": 60},
    )
    approval = req.json()

    from uuid import UUID

    row = await db_session.get(SandboxApproval, UUID(approval["id"]))
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()

    resp = await client.post(
        f"/api/v1/workspaces/{ctx['primary_ws_id']}/sandbox/scenarios/INC-002/activate",
        headers={"Authorization": f"Bearer {app_token}"},
        json={
            "approval_id": approval["id"],
            "plan_hash": approval["plan_hash"],
            "duration_seconds": 60,
        },
    )
    assert resp.status_code == 409


def test_ground_truth_dataset_valid_and_isolated() -> None:
    """Ground-truth dataset is valid JSON and covers all 5 scenarios."""
    gt_path = (
        Path(__file__).resolve().parents[2] / "fixtures" / "evaluation" / "incident_scenarios.json"
    )
    data = json.loads(gt_path.read_text(encoding="utf-8"))
    assert data["evaluator_only"] is True
    ids = {s["scenario_id"] for s in data["scenarios"]}
    assert ids == {"INC-001", "INC-002", "INC-003", "INC-004", "INC-005"}
