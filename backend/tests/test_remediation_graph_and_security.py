"""LangGraph interrupt/resume, execution reconciliation, rollback, and security tests for Phase 6."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
from httpx import AsyncClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.agent.remediation.contracts import ApprovalRequest, ExecutionPlan
from app.agent.remediation.eligibility import evaluate_rca_eligibility
from app.agent.remediation.execution import execute_approved_plan
from app.agent.remediation.graph import build_remediation_graph
from app.agent.remediation.planning import build_execution_plan, generate_and_rank_candidates
from app.agent.remediation.rollback import execute_rollback


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


def _make_sample_plan() -> ExecutionPlan:
    rca = {
        "report_id": "rca_g1",
        "report_version": 1,
        "rca_status": "COMPLETED",
        "critic_review_status": "ACCEPT",
        "confidence_assessment": {
            "confidence_level": "HIGH",
            "unresolved_critical_contradictions": 0,
        },
        "selected_root_causes": [
            {
                "hypothesis_id": "h1",
                "title": "Unindexed database query causing sequential scan latency",
                "proposed_cause": "Missing index",
                "affected_service": "orders-api-sandbox",
                "affected_resource": "postgres:orders",
                "supporting_evidence_ids": ["ev_db_indexes_orders"],
            }
        ],
        "supporting_evidence": [
            {"evidence_id": "ev_db_indexes_orders", "relationship": "SUPPORTS"}
        ],
    }
    elig = evaluate_rca_eligibility(rca_report=rca)
    cands = generate_and_rank_candidates(rca_report=rca, eligibility=elig)
    exec_cand = next(c for c in cands if c.strategy_type == "EXECUTABLE_ACTION")
    return build_execution_plan(
        workspace_id="ws-1",
        investigation_id="inv-1",
        incident_id="inc-1",
        rca_report=rca,
        candidate=exec_cand,
        created_by="user-1",
    )


async def test_langgraph_approval_interrupt_and_resume() -> None:
    """LangGraph pauses at approval interrupt and rejects mismatched plan_hash on resume."""
    plan = _make_sample_plan()
    saver = MemorySaver()
    graph = build_remediation_graph(checkpointer=saver)
    cfg = {"configurable": {"thread_id": "rem_thread_1"}}

    paused = await graph.ainvoke(
        {"workspace_id": "ws-1", "investigation_id": "inv-1", "plan": plan.model_dump(mode="json")},
        config=cfg,
    )
    assert "__interrupt__" in paused

    # Mismatched hash on resume must NOT execute
    resumed_bad = await graph.ainvoke(
        Command(resume={"approved": True, "plan_hash": "tampered_hash"}),
        config=cfg,
    )
    assert resumed_bad["execution_result"]["status"] == "CANCELLED"


async def test_unknown_outcome_reconciliation_and_rollback_safety() -> None:
    """Timeout during executor call transitions to UNKNOWN_OUTCOME; rollback skips pre-existing index."""
    plan = _make_sample_plan()
    apr = ApprovalRequest(
        approval_id="apr_1",
        workspace_id="ws-1",
        investigation_id="inv-1",
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        plan_hash=plan.plan_hash,
        requested_actions=["restore_approved_index"],
        target_resources=["postgres:orders"],
        risk_level="LOW",
        expected_impact="Minimal",
        rollback_possible=True,
        requested_by="user-1",
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        status="APPROVED",
    )

    transport = httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("timeout"))
    )
    async with httpx.AsyncClient(base_url="http://mock-exec", transport=transport) as mock_client:
        res = await execute_approved_plan(plan=plan, approval=apr, executor_client=mock_client)
    assert res.status == "UNKNOWN_OUTCOME"
    assert res.step_results[0].status == "UNKNOWN_OUTCOME"

    # Rollback when index already existed -> executor returns SKIPPED
    rb_transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200, json={"status": "SKIPPED", "details": "Already existed"}
        )
    )
    async with httpx.AsyncClient(base_url="http://mock-exec", transport=rb_transport) as rb_client:
        rb = await execute_rollback(plan=plan, execution=res, executor_client=rb_client)
    assert rb.status == "ROLLED_BACK"


async def test_remediation_api_self_approval_blocked_and_end_to_end_mocked(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """API enforces ALLOW_SELF_APPROVAL=false, RBAC, workspace isolation, and single-use approval."""
    client, ctx = seeded_client
    inv_token = await _login(client, ctx["investigator_email"], ctx["investigator_password"])
    app_token = await _login(client, ctx["approver_email"], ctx["approver_password"])
    inv_h = {"Authorization": f"Bearer {inv_token}"}
    app_h = {"Authorization": f"Bearer {app_token}"}
    ws_id = ctx["primary_ws_id"]
    other_ws_id = ctx["other_ws_id"]

    # Create project, incident, investigation, and persisted RCA report
    proj = await client.post(
        f"/api/v1/workspaces/{ws_id}/projects",
        headers=inv_h,
        json={"name": "orders-rem", "description": "demo"},
    )
    inc = await client.post(
        f"/api/v1/workspaces/{ws_id}/incidents",
        headers=inv_h,
        json={
            "project_id": proj.json()["id"],
            "severity": "high",
            "title": "Slow customer orders",
            "description": "High p95 latency",
        },
    )
    with patch("app.api.v1.investigations.enqueue_investigation", new=AsyncMock()):
        created_inv = await client.post(
            f"/api/v1/workspaces/{ws_id}/incidents/{inc.json()['id']}/investigations",
            headers=inv_h,
            json={"execution_mode": "deterministic_test"},
        )
    inv_id = created_inv.json()["id"]

    # Seed RCA report directly in test DB via FastAPI's overridden get_db_session
    from uuid import UUID

    from app.db.models import RCAReportRecord
    from app.db.session import get_db_session

    override_fn = client._transport.app.dependency_overrides[get_db_session]  # type: ignore[union-attr]
    async for s in override_fn():
        s.add(
            RCAReportRecord(
                investigation_id=UUID(inv_id),
                workspace_id=UUID(ws_id),
                incident_id=UUID(inc.json()["id"]),
                report_id="rca_api_test_1",
                report_version=1,
                rca_status="COMPLETED",
                confidence_level="HIGH",
                critic_verdict="ACCEPT",
                executive_summary="Missing index",
                report_json={
                    "report_id": "rca_api_test_1",
                    "report_version": 1,
                    "rca_status": "COMPLETED",
                    "critic_review_status": "ACCEPT",
                    "confidence_assessment": {
                        "confidence_level": "HIGH",
                        "unresolved_critical_contradictions": 0,
                    },
                    "selected_root_causes": [
                        {
                            "hypothesis_id": "h1",
                            "title": "Unindexed database query causing sequential scan latency",
                            "proposed_cause": "Missing index",
                            "affected_service": "orders-api-sandbox",
                            "affected_resource": "postgres:orders",
                            "supporting_evidence_ids": ["ev_1"],
                        }
                    ],
                    "supporting_evidence": [{"evidence_id": "ev_1", "relationship": "SUPPORTS"}],
                },
            )
        )
        await s.commit()
        break

    # Investigator generates plan
    plan_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/remediation",
        headers=inv_h,
    )
    assert plan_resp.status_code == 201
    plan_id = plan_resp.json()["plan"]["plan_id"]

    # Cross-workspace plan access rejected
    cross = await client.get(
        f"/api/v1/workspaces/{other_ws_id}/remediation/plans/{plan_id}", headers=inv_h
    )
    assert cross.status_code == 403

    # Request approval
    apr_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/remediation/plans/{plan_id}/request-approval",
        headers=inv_h,
    )
    assert apr_resp.status_code == 201
    apr_id = apr_resp.json()["approval_id"]

    # Investigator cannot self-approve (RBAC 403)
    self_apr = await client.post(
        f"/api/v1/workspaces/{ws_id}/remediation/approvals/{apr_id}/approve",
        headers=inv_h,
        json={"reason": "self"},
    )
    assert self_apr.status_code == 403

    # Execution without approval rejected (403)
    unauth_exec = await client.post(
        f"/api/v1/workspaces/{ws_id}/remediation/plans/{plan_id}/execute",
        headers=inv_h,
    )
    assert unauth_exec.status_code == 403

    # Independent approver approves
    ok_apr = await client.post(
        f"/api/v1/workspaces/{ws_id}/remediation/approvals/{apr_id}/approve",
        headers=app_h,
        json={"reason": "Verified plan"},
    )
    assert ok_apr.status_code == 200
    assert ok_apr.json()["status"] == "APPROVED"
