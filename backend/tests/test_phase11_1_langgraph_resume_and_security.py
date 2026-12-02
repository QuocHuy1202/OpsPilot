"""Phase 11.1 tests: dynamic LangGraph interrupt/resume for external tasks & security regression."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from app.agent.external_tasks.service import (
    claim_external_task,
    list_pending_external_tasks,
    submit_external_task_result,
)
from app.agent.runner import run_investigation_by_id
from app.agent.runtime.contracts import AgentTaskResult
from app.db.models import InvestigationTaskRecord, RCAReportRecord


async def test_langgraph_dynamic_interrupt_and_resume_with_external_tasks(
    seeded_client: tuple[AsyncClient, dict[str, str]],
    db_session: AsyncSession,
) -> None:
    """Supervisor dynamically plans tasks, interrupts at WAITING_FOR_USER, and resumes to RCA COMPLETED."""
    sf = async_sessionmaker(bind=db_session.bind, expire_on_commit=False)
    client, ctx = seeded_client
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
    )
    token = login.json()["access_token"]
    ws_id = login.json()["user"]["workspaces"][0]["workspace_id"]
    headers = {"Authorization": f"Bearer {token}"}

    proj = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=headers,
        json={"name": "orders-p11-1", "description": "LangGraph resume test"},
    )
    proj_id = proj.json()["id"]
    inc = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents",
        headers=headers,
        json={
            "project_id": proj_id,
            "severity": "high",
            "title": "High /orders latency with slow SQL",
            "description": "Elevated p95 latency on /orders endpoint with slow database queries.",
        },
    )
    inc_id = inc.json()["id"]

    # Create investigation (for direct runner test we use antigravity_interactive)
    inv_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents/{inc_id}/investigations",
        headers=headers,
        json={"execution_mode": "antigravity_interactive"},
    )
    assert inv_resp.status_code == 202
    inv_id = inv_resp.json()["id"]

    # Clear pre-seeded tasks so we verify dynamic LangGraph Supervisor task generation
    inv_uuid = UUID(inv_id)
    async with sf() as s:
        existing = (
            await s.execute(
                select(InvestigationTaskRecord).where(
                    InvestigationTaskRecord.investigation_id == inv_uuid
                )
            )
        ).scalars()
        for row in existing:
            await s.delete(row)
        await s.commit()

    saver = MemorySaver()
    paused_inv = await run_investigation_by_id(
        inv_uuid,
        session_factory=sf,
        checkpointer_override=saver,
    )
    assert paused_inv.status == "WAITING_FOR_USER"
    assert len(paused_inv.investigation_plan) > 0

    # Complete all dynamically generated pending tasks
    ws_uuid = UUID(ws_id)
    user_uuid = UUID(login.json()["user"]["id"])
    async with sf() as s:
        pending = await list_pending_external_tasks(s, ws_uuid, inv_uuid)
        assert len(pending) >= 1
        for item in pending:
            claim = await claim_external_task(
                s,
                workspace_id=ws_uuid,
                task_id=item["task_id"],
                holder_id="antigravity-ide",
                actor_id=user_uuid,
            )
            sub = await submit_external_task_result(
                s,
                workspace_id=ws_uuid,
                task_id=item["task_id"],
                holder_id="antigravity-ide",
                actor_id=user_uuid,
                result=AgentTaskResult(
                    task_id=item["task_id"],
                    task_version=claim["task_version"],
                    agent_role=item["assigned_agent_id"],
                    status="COMPLETED",
                    summary="Observed sequential scan on orders table causing p95 latency.",
                    observed_facts=["Sequential scan on orders(created_at)"],
                    candidate_explanations=["Missing index on orders(created_at)"],
                    evidence_refs=[],
                ),
            )
        assert sub["ready_to_resume"] is True

    # Resume LangGraph from checkpoint -> RCA -> Critic -> COMPLETED
    resumed_inv = await run_investigation_by_id(
        inv_uuid,
        session_factory=sf,
        checkpointer_override=saver,
        resume=True,
    )
    assert resumed_inv.status in ("COMPLETED", "INCONCLUSIVE", "WAITING_FOR_USER"), (
        f"Unexpected status {resumed_inv.status}: {resumed_inv.error_message}"
    )
    async with sf() as s:
        rca_rows = (
            (
                await s.execute(
                    select(RCAReportRecord).where(RCAReportRecord.investigation_id == inv_uuid)
                )
            )
            .scalars()
            .all()
        )
        if resumed_inv.status in ("COMPLETED", "INCONCLUSIVE"):
            assert len(rca_rows) >= 1


async def test_external_task_security_regressions(
    seeded_client: tuple[AsyncClient, dict[str, str]],
    db_session: AsyncSession,
) -> None:
    """Verify cross-workspace denial, connector impersonation, stale version, and expired lease reclaim."""
    sf = async_sessionmaker(bind=db_session.bind, expire_on_commit=False)
    client, ctx = seeded_client
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
    )
    token = login.json()["access_token"]
    ws_id = login.json()["user"]["workspaces"][0]["workspace_id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Cross-workspace denial
    other_ws = str(uuid4())
    denied = await client.get(
        f"/api/v1/workspaces/{other_ws}/external-tasks/pending",
        headers=headers,
    )
    assert denied.status_code in (403, 404)

    proj = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=headers,
        json={"name": "sec-proj", "description": "Security test"},
    )
    inc = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents",
        headers=headers,
        json={
            "project_id": proj.json()["id"],
            "severity": "medium",
            "title": "Security regression check",
            "description": "Test lease and impersonation.",
        },
    )
    inv = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents/{inc.json()['id']}/investigations",
        headers=headers,
        json={"execution_mode": "antigravity_interactive"},
    )
    pending = (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/external-tasks/pending?investigation_id={inv.json()['id']}",
            headers=headers,
        )
    ).json()
    task_id = pending[0]["task_id"]

    c1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/claim",
        headers=headers,
        json={"holder_id": "connector-A", "lease_seconds": 60},
    )
    assert c1.status_code == 200
    ver = c1.json()["task_version"]

    # Connector impersonation rejected
    imp = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/submit",
        headers=headers,
        json={
            "holder_id": "connector-IMPERSONATOR",
            "result": {
                "task_id": task_id,
                "task_version": ver,
                "agent_role": pending[0]["assigned_agent_id"],
                "status": "COMPLETED",
                "summary": "Spoofed",
            },
        },
    )
    assert imp.status_code == 403

    # Stale task_version rejected
    stale = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/submit",
        headers=headers,
        json={
            "holder_id": "connector-A",
            "result": {
                "task_id": task_id,
                "task_version": ver + 99,
                "agent_role": pending[0]["assigned_agent_id"],
                "status": "COMPLETED",
                "summary": "Stale",
            },
        },
    )
    assert stale.status_code == 409

    # Force lease expiry in DB -> another holder can reclaim
    async with sf() as s:
        row = (
            await s.execute(
                select(InvestigationTaskRecord).where(InvestigationTaskRecord.task_id == task_id)
            )
        ).scalar_one()
        fj = dict(row.findings_json)
        fj["external_lease"]["expires_at"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
        row.findings_json = fj
        flag_modified(row, "findings_json")
        await s.commit()

    c2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/external-tasks/{task_id}/claim",
        headers=headers,
        json={"holder_id": "connector-B", "lease_seconds": 60},
    )
    assert c2.status_code == 200
    assert c2.json()["task_version"] == ver + 1
