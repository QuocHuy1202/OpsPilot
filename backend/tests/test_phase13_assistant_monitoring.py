"""Phase 13 tests: Conversational Assistant, Monitoring, Scheduler, Notifications & Security."""

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.agent.budget import BudgetManager
from app.agent.graph import (
    GraphRuntimeContext,
    register_runtime_context,
    supervisor_assess_node,
    unregister_runtime_context,
)
from app.agent.optimization.contracts import OptimizationPolicy
from app.api.v1.optimization import _WORKSPACE_POLICIES
from app.assistant.intent_router import classify_intent
from app.assistant.workflow_router import select_workflow
from app.monitoring.anomaly_detection import evaluate_samples


async def _login_headers(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_intent_router_and_workflow_router() -> None:
    res_health = classify_intent(
        message="Check health of orders-api-sandbox",
        has_active_investigation=False,
    )
    assert res_health.intent == "SERVICE_HEALTH_CHECK"
    assert res_health.provenance == "DETERMINISTIC_ROUTER"
    assert select_workflow(res_health.intent) == "READ_ONLY_TOOL"

    res_inv = classify_intent(
        message="Investigate why orders-api-sandbox is slow",
        has_active_investigation=False,
    )
    assert res_inv.intent == "INCIDENT_INVESTIGATION"
    assert res_inv.extracted_service == "orders-api-sandbox"
    assert select_workflow(res_inv.intent) == "LANGGRAPH_INVESTIGATION"

    res_unsafe = classify_intent(
        message="drop table incidents in prod",
        has_active_investigation=False,
    )
    assert res_unsafe.intent == "UNSUPPORTED_REQUEST"


def test_deterministic_anomaly_detection_never_treats_missing_as_healthy() -> None:
    missing = evaluate_samples(
        samples=[],
        comparison="gt",
        threshold=0.05,
        telemetry_available=False,
    )
    assert missing.status == "TELEMETRY_UNAVAILABLE"
    assert missing.anomalous is False

    insufficient = evaluate_samples(
        samples=[0.01],
        comparison="gt",
        threshold=0.05,
        min_samples=3,
    )
    assert insufficient.status == "INSUFFICIENT_DATA"

    hit = evaluate_samples(
        samples=[0.02, 0.08, 0.11],
        comparison="gt",
        threshold=0.05,
        min_samples=2,
        consecutive_required=2,
    )
    assert hit.status == "ANOMALY"
    assert hit.anomalous is True


@pytest.mark.asyncio
async def test_phase12_1_sufficiency_and_followup_wired_into_supervisor_assess() -> None:
    ws_id = uuid4()
    inv_id = str(uuid4())
    emitted: list[tuple[str, dict[str, Any]]] = []

    async def _emit(event_type: str, payload: dict[str, Any]) -> None:
        emitted.append((event_type, payload))

    async def _not_cancelling() -> bool:
        return False

    register_runtime_context(
        inv_id,
        GraphRuntimeContext(
            budget=BudgetManager(
                max_supervisor_rounds=5,
                max_tasks=10,
                max_parallel_workers=4,
                max_tool_calls=20,
                max_llm_calls=20,
                max_total_tokens=20000,
                max_duration_seconds=300,
                max_estimated_cost_usd=1.0,
            ),
            session_factory=None,  # type: ignore[arg-type]
            emit_event=_emit,
            is_cancelling=_not_cancelling,
        ),
    )
    _WORKSPACE_POLICIES[str(ws_id)] = OptimizationPolicy(
        policy_version="opt-11",
        mode="optimized",
        early_stopping_enabled=True,
    )
    try:
        state = {
            "workspace_id": str(ws_id),
            "investigation_id": inv_id,
            "execution_mode": "deterministic_test",
            "agent_findings": [{"agent_id": "metrics_agent", "candidate_explanations": []}],
            "evidence_records": [{"evidence_id": "ev-1"}],
            "contradictions": [],
        }
        await supervisor_assess_node(state)
        assert any(et == "optimization.sufficiency_evaluated" for et, _ in emitted)
        assert any(et == "optimization.followup_ranked" for et, _ in emitted)
    finally:
        unregister_runtime_context(inv_id)
        _WORKSPACE_POLICIES.pop(str(ws_id), None)


@pytest.mark.asyncio
async def test_assistant_conversations_idempotency_ownership_and_investigation_e2e(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, ctx = seeded_client
    ws_id = ctx["primary_ws_id"]
    inv_headers = await _login_headers(
        client, ctx["investigator_email"], ctx["investigator_password"]
    )
    app_headers = await _login_headers(client, ctx["approver_email"], ctx["approver_password"])

    # Create conversation
    c_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations",
        headers=inv_headers,
        json={"title": "Orders Chat", "service_name": "orders-api-sandbox"},
    )
    assert c_resp.status_code == 200
    conv_id = c_resp.json()["id"]

    # Ownership isolation: approver cannot read investigator's private conversation
    forbidden = await client.get(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=app_headers,
    )
    assert forbidden.status_code == 403

    # Idempotent message submission (read-only service health)
    m1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={"content": "Check health of orders-api-sandbox", "idempotency_key": "idem-1"},
    )
    assert m1.status_code == 200
    m1_dup = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={"content": "Check health of orders-api-sandbox", "idempotency_key": "idem-1"},
    )
    assert m1_dup.status_code == 200
    assert m1_dup.json()["run"]["id"] == m1.json()["run"]["id"]

    # SSE event stream with Last-Event-ID=0
    run_id = m1.json()["run"]["id"]
    sse = await client.get(
        f"/api/v1/workspaces/{ws_id}/assistant/runs/{run_id}/events",
        headers={**inv_headers, "Last-Event-ID": "0"},
    )
    assert sse.status_code == 200
    assert "assistant.run.started" in sse.text

    # Natural-language investigation in antigravity_interactive -> WAITING_FOR_USER
    m2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={
            "content": "Investigate why orders-api-sandbox is slow",
            "execution_mode": "antigravity_interactive",
        },
    )
    assert m2.status_code == 200
    assert m2.json()["run"]["status"] == "WAITING_FOR_USER"
    assert m2.json()["run"]["linked_investigation_id"] is not None
    assert m2.json()["run"]["waiting_instruction"] is not None


@pytest.mark.asyncio
async def test_monitoring_dedup_scheduler_notifications_and_reports(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, ctx = seeded_client
    ws_id = ctx["primary_ws_id"]
    inv_headers = await _login_headers(
        client, ctx["investigator_email"], ctx["investigator_password"]
    )

    # Create rule defaulting to NOTIFY_ONLY
    r_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/monitoring/rules",
        headers=inv_headers,
        json={
            "name": "Orders Error Rate",
            "service_name": "orders-api-sandbox",
            "metric_name": "http_error_rate",
            "comparison": "gt",
            "threshold": 0.05,
            "severity": "high",
        },
    )
    assert r_resp.status_code == 200
    rule_id = r_resp.json()["id"]
    assert r_resp.json()["auto_investigation_policy"] == "NOTIFY_ONLY"

    # Trigger anomaly twice -> deduplicated into 1 FIRING alert
    ev1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/monitoring/rules/{rule_id}/evaluate",
        headers=inv_headers,
        json={"samples": [0.15], "telemetry_available": True},
    )
    assert ev1.status_code == 200
    assert ev1.json()["anomalous"] is True
    assert ev1.json()["deduplicated"] is False

    ev2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/monitoring/rules/{rule_id}/evaluate",
        headers=inv_headers,
        json={"samples": [0.20], "telemetry_available": True},
    )
    assert ev2.status_code == 200
    assert ev2.json()["deduplicated"] is True

    alerts = await client.get(
        f"/api/v1/workspaces/{ws_id}/monitoring/alerts",
        headers=inv_headers,
    )
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1

    # Notification created and unread_count == 1
    notifs = await client.get(f"/api/v1/workspaces/{ws_id}/notifications", headers=inv_headers)
    assert notifs.status_code == 200
    assert notifs.json()["unread_count"] >= 1
    notif_id = notifs.json()["items"][0]["id"]

    read_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/notifications/{notif_id}/read",
        headers=inv_headers,
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["read_at"] is not None

    # Create & trigger scheduled job twice in same bucket -> idempotent run
    j_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/scheduled-jobs",
        headers=inv_headers,
        json={"name": "Health Check", "job_type": "PERIODIC_HEALTH_CHECK", "interval_seconds": 300},
    )
    assert j_resp.status_code == 200
    job_id = j_resp.json()["id"]

    t1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/scheduled-jobs/{job_id}/trigger",
        headers=inv_headers,
    )
    t2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/scheduled-jobs/{job_id}/trigger",
        headers=inv_headers,
    )
    assert t1.status_code == 200 and t2.status_code == 200
    assert t1.json()["id"] == t2.json()["id"]

    # Operational report reflects Degraded (firing alert)
    rep = await client.get(
        f"/api/v1/workspaces/{ws_id}/reports?report_type=CURRENT_SYSTEM_HEALTH",
        headers=inv_headers,
    )
    assert rep.status_code == 200
    assert rep.json()["health_classification"] == "Degraded"
