"""Tests for External Project Integration, Local Connector security, and Assistant analysis."""

from pathlib import Path

import pytest
from httpx import AsyncClient

from app.projects.discovery import scan_project_directory
from app.projects.security import redact_sensitive_content, validate_authorized_path


async def _login_headers(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_security_guards_block_traversal_excluded_and_redact_secrets(tmp_path: Path) -> None:
    proj = tmp_path / "ext-app"
    proj.mkdir()
    (proj / ".env").write_text(
        "DATABASE_URL=postgresql://user:supersecret@localhost/db\n", encoding="utf-8"
    )
    (proj / "node_modules").mkdir()
    (proj / "node_modules" / "dep.js").write_text("console.log('ignored');", encoding="utf-8")
    (proj / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\nAPI_KEY = 'secret_token_123456'\n"
        "@app.get('/items')\ndef list_items():\n    return []\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        validate_authorized_path(proj, "../outside.txt")
    with pytest.raises(ValueError):
        validate_authorized_path(proj, ".env")
    with pytest.raises(ValueError):
        validate_authorized_path(proj, "node_modules/dep.js")

    red = redact_sensitive_content("postgres://admin:mypw@host:5432/db")
    assert "mypw" not in red

    scan = scan_project_directory(proj)
    assert "python" in scan["detected_stack"]["languages"]
    assert "FastAPI" in scan["detected_stack"]["frameworks"]
    assert any("/items" in r for r in scan["detected_stack"]["api_routes"])
    indexed_paths = {f["relative_path"] for f in scan["files"]}
    assert "main.py" in indexed_paths
    assert ".env" not in indexed_paths
    assert "node_modules/dep.js" not in indexed_paths
    main_entry = next(f for f in scan["files"] if f["relative_path"] == "main.py")
    assert "secret_token_123456" not in main_entry["redacted_content"]


@pytest.mark.asyncio
async def test_external_project_lifecycle_assistant_isolation_and_revocation(
    seeded_client: tuple[AsyncClient, dict[str, str]],
    tmp_path: Path,
) -> None:
    client, ctx = seeded_client
    ws_id = ctx["primary_ws_id"]
    other_ws = ctx["other_ws_id"]
    inv_headers = await _login_headers(
        client, ctx["investigator_email"], ctx["investigator_password"]
    )

    # Prepare isolated external test project outside OpsPilot repo
    ext_dir = tmp_path / "FlowForgeTest"
    ext_dir.mkdir()
    (ext_dir / "app.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/health')\ndef health():\n    return {'ok': True}\n",
        encoding="utf-8",
    )

    # Reject non-readonly or missing consent
    bad_rw = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects",
        headers=inv_headers,
        json={
            "name": "Bad",
            "root_path": str(ext_dir),
            "read_only": False,
            "consent_granted": True,
        },
    )
    assert bad_rw.status_code == 403

    bad_consent = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects",
        headers=inv_headers,
        json={
            "name": "Bad",
            "root_path": str(ext_dir),
            "read_only": True,
            "consent_granted": False,
        },
    )
    assert bad_consent.status_code == 409

    # Register valid external project
    reg = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects",
        headers=inv_headers,
        json={
            "name": "FlowForgeTest",
            "connection_type": "local_directory",
            "root_path": str(ext_dir),
            "read_only": True,
            "consent_granted": True,
        },
    )
    assert reg.status_code == 200
    proj_id = reg.json()["id"]

    # Connector heartbeat & sync
    hb = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects/connector/heartbeat",
        headers=inv_headers,
        json={"holder_id": "test-connector", "host_os": "windows", "allowed_roots": [str(ext_dir)]},
    )
    assert hb.status_code == 200

    scan = scan_project_directory(ext_dir)
    sync = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects/{proj_id}/sync",
        headers=inv_headers,
        json=scan,
    )
    assert sync.status_code == 200
    assert sync.json()["status"] == "CONNECTED"

    # Cross-workspace isolation
    cross = await client.get(
        f"/api/v1/workspaces/{other_ws}/external-projects",
        headers=inv_headers,
    )
    assert cross.status_code == 403

    # Read-only project tool execution
    routes_res = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects/{proj_id}/tools/discover_api_routes",
        headers=inv_headers,
        json={},
    )
    assert routes_res.status_code == 200
    assert any("/health" in r for r in routes_res.json()["api_routes"])

    # Project-aware Assistant query
    conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations",
        headers=inv_headers,
        json={"title": "Analyze FlowForgeTest"},
    )
    conv_id = conv.json()["id"]
    msg = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={
            "content": "Discover API routes in this project",
            "external_project_id": proj_id,
        },
    )
    assert msg.status_code == 200
    assert "Static Code Analysis" in msg.json()["assistant_message"]["content"]

    # Revoke / disconnect -> subsequent tool calls blocked (403)
    disc = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects/{proj_id}/disconnect",
        headers=inv_headers,
    )
    assert disc.status_code == 200
    assert disc.json()["status"] == "REVOKED"

    blocked_tool = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-projects/{proj_id}/tools/get_project_overview",
        headers=inv_headers,
        json={},
    )
    assert blocked_tool.status_code == 403
