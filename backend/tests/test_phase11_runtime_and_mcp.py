"""Phase 11 AgentRuntime, External Task Lease, and Antigravity MCP orchestration tests."""

from httpx import AsyncClient

from app.agent.runtime.registry import get_runtime_registry


async def test_runtime_registry_health_and_fail_closed() -> None:
    """Runtime registry probes capabilities honestly without fabricating READY for uninstalled CLIs."""
    reg = get_runtime_registry()
    healths = {h.mode: h for h in await reg.list_health()}
    assert healths["deterministic_test"].status == "READY"
    assert healths["antigravity_interactive"].status == "INTERACTIVE_READY"
    assert healths["antigravity_interactive"].autonomous_supported is False
    assert healths["codex_app_server"].status in (
        "UNSUPPORTED",
        "NOT_INSTALLED",
        "NOT_AUTHENTICATED",
    )


async def test_antigravity_interactive_investigation_and_mcp_task_lifecycle(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Interactive investigation seeds pending tasks, enforces atomic claims, rejects fabricated refs, and accepts valid MCP results."""
    client, ctx = seeded_client
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    ws_id = login.json()["user"]["workspaces"][0]["workspace_id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Runtimes endpoint returns probed statuses
    rt = await client.get(f"/api/v1/workspaces/{ws_id}/runtimes", headers=headers)
    assert rt.status_code == 200
    assert any(
        r["mode"] == "antigravity_interactive" and r["status"] == "INTERACTIVE_READY"
        for r in rt.json()
    )

    # 2. Unsupported runtime fails closed (no silent fallback)
    proj_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=headers,
        json={"name": "orders-platform", "description": "Phase 11 test project"},
    )
    assert proj_resp.status_code == 201
    proj_id = proj_resp.json()["id"]
    inc_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents",
        headers=headers,
        json={
            "project_id": proj_id,
            "severity": "high",
            "title": "Slow /orders API latency",
            "description": "Elevated p95 latency on /orders endpoint.",
        },
    )
    assert inc_resp.status_code == 201
    inc_id = inc_resp.json()["id"]

    codex_fail = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents/{inc_id}/investigations",
        headers=headers,
        json={"execution_mode": "codex_app_server"},
    )
    assert codex_fail.status_code == 409

    # 3. Create antigravity_interactive investigation -> WAITING_FOR_USER + 3 PENDING tasks
    inv_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents/{inc_id}/investigations",
        headers=headers,
        json={"execution_mode": "antigravity_interactive"},
    )
    assert inv_resp.status_code == 202
    inv_data = inv_resp.json()
    assert inv_data["status"] == "WAITING_FOR_USER"
    assert inv_data["execution_mode"] == "antigravity_interactive"
    inv_id = inv_data["id"]

    # 4. MCP /mcp/agent tools/list exposes 20 read-only tools + 9 task tools
    mcp_list = await client.post(
        f"/api/v1/workspaces/{ws_id}/mcp/agent",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert mcp_list.status_code == 200
    names = {t["name"] for t in mcp_list.json()["result"]["tools"]}
    assert "list_pending_agent_tasks" in names
    assert "claim_agent_task" in names
    assert "submit_agent_task_result" in names

    # 5. Claim pending task, verify duplicate claim is blocked (409)
    pending = await client.get(
        f"/api/v1/workspaces/{ws_id}/external-tasks/pending?investigation_id={inv_id}",
        headers=headers,
    )
    assert pending.status_code == 200
    tasks = pending.json()
    assert len(tasks) == 3
    task_id = tasks[0]["task_id"]

    claim1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/claim",
        headers=headers,
        json={"holder_id": "antigravity-ide-1", "lease_seconds": 180},
    )
    assert claim1.status_code == 200
    task_ver = claim1.json()["task_version"]

    dup_claim = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/claim",
        headers=headers,
        json={"holder_id": "antigravity-ide-2", "lease_seconds": 180},
    )
    assert dup_claim.status_code == 409

    # 6. Fabricated evidence_refs must be rejected
    bad_submit = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/submit",
        headers=headers,
        json={
            "holder_id": "antigravity-ide-1",
            "result": {
                "task_id": task_id,
                "task_version": task_ver,
                "agent_role": tasks[0]["assigned_agent_id"],
                "status": "COMPLETED",
                "summary": "Observed high latency",
                "evidence_refs": ["ev-fabricated-999"],
            },
        },
    )
    assert bad_submit.status_code == 403

    # 7. Valid submission without fabricated refs succeeds
    good_submit = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/submit",
        headers=headers,
        json={
            "holder_id": "antigravity-ide-1",
            "result": {
                "task_id": task_id,
                "task_version": task_ver,
                "agent_role": tasks[0]["assigned_agent_id"],
                "status": "COMPLETED",
                "summary": "Verified latency spike via authorized MCP tools",
                "observed_facts": ["p95 latency elevated on /orders"],
                "evidence_refs": [],
            },
        },
    )
    assert good_submit.status_code == 200
    assert good_submit.json()["status"] == "COMPLETED"
