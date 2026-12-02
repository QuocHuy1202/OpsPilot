"""Authentication, RBAC, and workspace isolation tests."""

from datetime import timedelta
from uuid import uuid4

from httpx import AsyncClient

from app.core.security import create_access_token


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


async def test_unauthorized_access_rejected(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Missing token returns structured 401 UNAUTHORIZED."""
    client, _ = seeded_client
    resp = await client.get("/api/v1/workspaces")
    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == "UNAUTHORIZED"
    assert "request_id" in body


async def test_invalid_credentials_rejected(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Wrong password returns 401 UNAUTHORIZED."""
    client, ctx = seeded_client
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": "wrong-password"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_expired_token_rejected(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Expired JWT returns 401 UNAUTHORIZED."""
    client, ctx = seeded_client
    expired = create_access_token(
        subject=uuid4(),
        email=ctx["investigator_email"],
        expires_delta=timedelta(minutes=-5),
    )
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_rbac_and_workspace_isolation(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Investigator can create project/incident; approver cannot; cross-workspace blocked."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    app_token = await _login(client, ctx["approver_email"], ctx["approver_password"])

    inv_headers = {"Authorization": f"Bearer {inv_token}"}
    app_headers = {"Authorization": f"Bearer {app_token}"}
    ws_id = ctx["primary_ws_id"]
    other_ws_id = ctx["other_ws_id"]

    # Approver cannot create a project (requires investigator or admin)
    forbidden_proj = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=app_headers,
        json={"name": "blocked-proj", "description": "should fail"},
    )
    assert forbidden_proj.status_code == 403
    assert forbidden_proj.json()["code"] == "FORBIDDEN"

    # Investigator can create a project and an incident
    proj_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=inv_headers,
        json={"name": "orders-api", "description": "Sandbox orders service"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    inc_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents",
        headers=inv_headers,
        json={
            "project_id": project_id,
            "severity": "high",
            "title": "Orders API p95 spike",
            "description": "Latency rose to 3.2s",
        },
    )
    assert inc_resp.status_code == 201

    # Cross-workspace access must fail closed with 403
    cross_ws = await client.get(
        f"/api/v1/workspaces/{other_ws_id}/incidents",
        headers=inv_headers,
    )
    assert cross_ws.status_code == 403
    assert cross_ws.json()["code"] == "FORBIDDEN"

    # Dashboard summary reflects actual persisted counts
    summary_resp = await client.get(
        f"/api/v1/workspaces/{ws_id}/summary",
        headers=app_headers,
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["project_count"] == 1
    assert summary["open_incident_count"] == 1
