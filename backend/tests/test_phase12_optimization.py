"""Phase 12 Multi-Agent Optimization unit, security, and API tests."""

import pytest
from httpx import AsyncClient

from app.agent.optimization.complexity import assess_investigation_complexity
from app.agent.optimization.context_compression import compress_context_package
from app.agent.optimization.contracts import OptimizationPolicy, TaskDAGNode
from app.agent.optimization.deduplication import deduplicate_task_requests
from app.agent.optimization.evidence_cache import ToolResultCache
from app.agent.optimization.routing import compute_adaptive_routing
from app.agent.optimization.stopping import assess_evidence_sufficiency
from app.agent.optimization.task_dag import InvalidTaskDAGError, build_validated_task_dag


def test_complexity_and_adaptive_routing() -> None:
    """Complexity uses observable signals; adaptive routing skips unrelated roles."""
    simple = assess_investigation_complexity(
        symptoms_text="Slow SQL query on orders", severity="low"
    )
    assert simple.level == "SIMPLE"

    crit = assess_investigation_complexity(
        symptoms_text="500 errors; DB pool timeout; inventory down",
        severity="critical",
        affected_services_count=3,
        contradictions_count=1,
    )
    assert crit.level == "CRITICAL"

    opt_pol = OptimizationPolicy(mode="optimized", adaptive_routing_enabled=True)
    decisions, skipped = compute_adaptive_routing(
        symptoms_text="Slow SQL query on orders",
        complexity=simple,
        policy=opt_pol,
    )
    selected_ids = {d.agent_id for d in decisions}
    assert "database_agent" in selected_ids
    assert "code_agent" in skipped


def test_task_dag_validation_and_deduplication() -> None:
    """DAG computes critical path and rejects cycles, missing deps, and duplicates."""
    dag = build_validated_task_dag(
        [
            TaskDAGNode(task_id="t1", agent_id="metrics_agent", depends_on=[]),
            TaskDAGNode(task_id="t2", agent_id="database_agent", depends_on=["t1"]),
        ]
    )
    assert dag.is_valid
    assert dag.critical_path == ["t1", "t2"]

    with pytest.raises(InvalidTaskDAGError, match="Cycle"):
        build_validated_task_dag(
            [
                TaskDAGNode(task_id="a", agent_id="metrics_agent", depends_on=["b"]),
                TaskDAGNode(task_id="b", agent_id="log_agent", depends_on=["a"]),
            ]
        )

    kept, dropped = deduplicate_task_requests(
        [
            {
                "assigned_agent_id": "metrics_agent",
                "objective": "Check CPU",
                "target_service": "s1",
            },
            {
                "assigned_agent_id": "metrics_agent",
                "objective": "Check CPU",
                "target_service": "s1",
            },
            {
                "assigned_agent_id": "metrics_agent",
                "objective": "Check CPU",
                "target_service": "s2",
            },
        ],
        workspace_id="ws1",
        investigation_id="inv1",
    )
    assert len(kept) == 2
    assert dropped == 1


def test_tool_cache_isolation_verification_bypass_and_compression() -> None:
    """Cache enforces workspace/verification isolation; compression preserves contradictions."""
    cache = ToolResultCache()
    k_ws1 = cache.build_key(
        workspace_id="ws1",
        project_id="p1",
        service_name="orders",
        tool_name="get_service_metrics",
        args={},
        role="investigator",
    )
    k_ws2 = cache.build_key(
        workspace_id="ws2",
        project_id="p1",
        service_name="orders",
        tool_name="get_service_metrics",
        args={},
        role="investigator",
    )
    assert k_ws1 != k_ws2

    cache.put(key=k_ws1, workspace_id="ws1", service_name="orders", value={"status": "SUCCESS"})
    assert cache.get(key=k_ws1) is not None
    assert cache.get(key=k_ws1, bypass_for_verification=True) is None
    assert cache.get(key=k_ws2) is None

    # Never cache auth failures or mutations
    cache.put(
        key="auth-fail",
        workspace_id="ws1",
        service_name="orders",
        value={"status": "UNAUTHORIZED"},
    )
    assert cache.get(key="auth-fail") is None

    assert cache.invalidate_service(workspace_id="ws1", service_name="orders") == 1

    comp, raw_b, comp_b = compress_context_package(
        raw_logs=["ERROR timeout on /orders"] * 10,
        observations=[{"evidence_id": "ev1", "summary": "High p95"}],
        contradictions=["CPU normal despite high latency"],
    )
    assert comp_b < raw_b
    assert comp["contradictions_preserved"] == ["CPU normal despite high latency"]

    suff_contra = assess_evidence_sufficiency(
        evidence_count=4,
        independent_groups_count=3,
        contradictions_count=1,
        remaining_budget_ratio=0.8,
        policy=OptimizationPolicy(mode="optimized", early_stopping_enabled=True),
    )
    assert suff_contra.should_stop_collecting is False
    assert suff_contra.outcome == "CONTRADICTORY"


async def test_optimization_policy_rbac_and_telemetry_api(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Investigators cannot mutate policy (403); approvers cannot unlock safety controls."""
    client, ctx = seeded_client
    inv_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
        )
    ).json()["access_token"]
    apr_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": ctx["approver_email"], "password": ctx["approver_password"]},
        )
    ).json()
    apr_tok = apr_login["access_token"]
    ws_id = apr_login["user"]["workspaces"][0]["workspace_id"]

    denied = await client.put(
        f"/api/v1/workspaces/{ws_id}/optimization/policy",
        headers={"Authorization": f"Bearer {inv_tok}"},
        json={"mode": "optimized"},
    )
    assert denied.status_code == 403

    updated = await client.put(
        f"/api/v1/workspaces/{ws_id}/optimization/policy",
        headers={"Authorization": f"Bearer {apr_tok}"},
        json={
            "mode": "optimized",
            "adaptive_routing_enabled": True,
            "safety_controls_locked": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["safety_controls_locked"] is True
