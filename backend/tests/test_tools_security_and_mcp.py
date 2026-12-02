"""Integration, security, resilience, and MCP tests for Phase 3 tools."""

import json
from pathlib import Path
from uuid import uuid4

from httpx import AsyncClient

from app.core.config import get_settings


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


async def test_rest_and_mcp_discovery_and_security_policies(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """REST and MCP enforce RBAC, workspace isolation, and reject unsafe inputs."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    inv_h = {"Authorization": f"Bearer {inv_token}"}
    ws_id = ctx["primary_ws_id"]
    other_ws_id = ctx["other_ws_id"]

    # REST discovery
    list_resp = await client.get(f"/api/v1/workspaces/{ws_id}/tools", headers=inv_h)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 20

    # Cross-workspace discovery rejected
    cross_resp = await client.get(f"/api/v1/workspaces/{other_ws_id}/tools", headers=inv_h)
    assert cross_resp.status_code == 403

    # MCP initialize, tools/list, and tools/call
    init_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/mcp",
        headers=inv_h,
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init_resp.status_code == 200
    assert init_resp.json()["result"]["serverInfo"]["name"] == "opspilot-tools"

    mcp_list = await client.post(
        f"/api/v1/workspaces/{ws_id}/mcp",
        headers=inv_h,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert mcp_list.status_code == 200
    assert len(mcp_list.json()["result"]["tools"]) == 20

    # MCP cross-workspace rejected
    mcp_cross = await client.post(
        f"/api/v1/workspaces/{other_ws_id}/mcp",
        headers=inv_h,
        json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
    )
    assert mcp_cross.status_code == 403

    # Security: cross-workspace project_id rejected by ToolExecutionGateway
    bad_proj = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/get_service_metrics/execute",
        headers=inv_h,
        json={"arguments": {"service_name": "orders-api-sandbox"}, "project_id": str(uuid4())},
    )
    assert bad_proj.status_code == 200
    assert bad_proj.json()["status"] == "FORBIDDEN"
    assert bad_proj.json()["error"]["code"] == "PROJECT_OUT_OF_SCOPE"

    # Security: path traversal & forbidden evaluation path rejected
    traversal = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/get_source_file/execute",
        headers=inv_h,
        json={"arguments": {"file_path": "../../.env"}},
    )
    assert traversal.status_code == 200
    assert traversal.json()["status"] in ("FORBIDDEN", "UNAVAILABLE")

    # Security: Git argument injection rejected
    git_inj = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/get_git_diff/execute",
        headers=inv_h,
        json={"arguments": {"base_rev": "--exec=whoami", "target_rev": "HEAD"}},
    )
    assert git_inj.status_code == 200
    assert git_inj.json()["status"] in ("INVALID_INPUT", "UNAVAILABLE")

    # Security: invalid table rejected by Pydantic schema
    bad_table = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/get_table_indexes/execute",
        headers=inv_h,
        json={"arguments": {"table_name": "users; DROP TABLE orders;"}},
    )
    assert bad_table.status_code == 200
    assert bad_table.json()["status"] == "INVALID_INPUT"

    # Security: arbitrary URL / SSRF path rejected by probe_endpoint
    ssrf = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/probe_endpoint/execute",
        headers=inv_h,
        json={
            "arguments": {
                "service_name": "orders-api-sandbox",
                "path": "http://169.254.169.254/latest",
            }
        },
    )
    assert ssrf.status_code == 200
    assert ssrf.json()["status"] == "INVALID_INPUT"

    # Verify tool_calls history persisted
    history = await client.get(f"/api/v1/workspaces/{ws_id}/tool-calls", headers=inv_h)
    assert history.status_code == 200
    assert len(history.json()) >= 4


async def test_resilience_when_providers_unavailable_and_git_fixture_real(
    seeded_client: tuple[AsyncClient, dict[str, str]],
    monkeypatch,
) -> None:
    """Tools return explicit UNAVAILABLE when providers are down and read real Git fixtures."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    inv_h = {"Authorization": f"Bearer {inv_token}"}
    ws_id = ctx["primary_ws_id"]

    # Point Prometheus to an unreachable port -> must return UNAVAILABLE, never fake metrics
    settings = get_settings()
    monkeypatch.setattr(settings, "prometheus_url", "http://127.0.0.1:59999")
    prom_fail = await client.post(
        f"/api/v1/workspaces/{ws_id}/tools/get_service_metrics/execute",
        headers=inv_h,
        json={"arguments": {"service_name": "orders-api-sandbox"}},
    )
    assert prom_fail.status_code == 200
    assert prom_fail.json()["status"] in ("UNAVAILABLE", "TIMEOUT")

    # Real Git fixture & deployment manifest tools (using repo fixtures path)
    repo_root = Path(__file__).resolve().parents[2]
    git_dir = repo_root / "fixtures" / "git-repo"
    dep_file = repo_root / "fixtures" / "deployments" / "deployments.json"
    if git_dir.exists() and dep_file.exists():
        monkeypatch.setattr(settings, "git_fixture_path", str(git_dir))
        monkeypatch.setattr(settings, "deployments_fixture_path", str(dep_file))

        commits = await client.post(
            f"/api/v1/workspaces/{ws_id}/tools/get_recent_commits/execute",
            headers=inv_h,
            json={"arguments": {"limit": 5}},
        )
        assert commits.status_code == 200
        assert commits.json()["status"] == "SUCCESS"
        assert len(commits.json()["data"]["commits"]) == 5

        # MCP tools/call on get_recent_deployments
        mcp_dep = await client.post(
            f"/api/v1/workspaces/{ws_id}/mcp",
            headers=inv_h,
            json={
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "get_recent_deployments", "arguments": {"limit": 3}},
            },
        )
        assert mcp_dep.status_code == 200
        res_payload = json.loads(mcp_dep.json()["result"]["content"][0]["text"])
        assert res_payload["status"] == "SUCCESS"
        assert res_payload["data"]["synthetic_demo_data"] is True
