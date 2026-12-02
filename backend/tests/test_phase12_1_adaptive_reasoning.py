"""Phase 12.1 Adaptive Reasoning, Accuracy Recovery, and Runtime Quality Gate tests."""

from typing import Any
from uuid import uuid4

import pytest

from app.agent.budget import BudgetManager
from app.agent.graph import (
    GraphRuntimeContext,
    register_runtime_context,
    supervisor_plan_node,
    unregister_runtime_context,
    validate_tasks_node,
)
from app.agent.optimization.adaptive_reasoning import (
    assess_evidence_sufficiency_v2,
    rank_followup_by_information_gain,
)
from app.agent.optimization.complexity import assess_investigation_complexity
from app.agent.optimization.contracts import OptimizationPolicy
from app.agent.optimization.evidence_cache import ToolResultCache
from app.agent.optimization.routing import compute_adaptive_routing
from app.api.v1.optimization import _WORKSPACE_POLICIES


def test_rank_followup_prioritizes_high_information_gain() -> None:
    gaps = rank_followup_by_information_gain(
        observed_metrics={"error_rate": 0.12, "p95_latency_ms": 450.0},
        already_invoked={"metrics_agent"},
        has_root_cause_signal=False,
        contradictions_count=0,
    )
    assert len(gaps) == 4
    assert gaps[0].target_agent_id == "service_agent"
    assert gaps[1].target_agent_id == "database_agent"


def test_rank_followup_returns_empty_when_root_cause_confirmed() -> None:
    gaps = rank_followup_by_information_gain(
        observed_metrics={"error_rate": 0.12, "p95_latency_ms": 450.0},
        already_invoked={"metrics_agent"},
        has_root_cause_signal=True,
        contradictions_count=0,
    )
    assert gaps == []


def test_sufficiency_v2_prevents_premature_stopping_without_rc_signal() -> None:
    suff = assess_evidence_sufficiency_v2(
        evidence_count=3,
        independent_groups_count=2,
        has_root_cause_signal=False,
        all_healthy_confirmed=False,
        contradictions_count=0,
        remaining_budget_ratio=0.7,
    )
    assert suff.outcome == "NEEDS_MORE_EVIDENCE"
    assert suff.should_stop_collecting is False

    suff_ok = assess_evidence_sufficiency_v2(
        evidence_count=4,
        independent_groups_count=2,
        has_root_cause_signal=True,
        all_healthy_confirmed=False,
        contradictions_count=0,
        remaining_budget_ratio=0.7,
    )
    assert suff_ok.outcome == "SUFFICIENT"
    assert suff_ok.should_stop_collecting is True


def test_adaptive_routing_does_not_misclassify_orders_checkout_as_db_only() -> None:
    symptoms = "Checkout orders-api-sandbox failing with 502 downstream inventory timeout"
    complexity = assess_investigation_complexity(
        symptoms_text=symptoms,
        severity="high",
    )
    decisions, skipped = compute_adaptive_routing(
        symptoms_text=symptoms,
        complexity=complexity,
        policy=OptimizationPolicy(adaptive_routing_enabled=True),
    )
    selected_agents = {d.agent_id for d in decisions if d.selected}
    assert "service_agent" in selected_agents
    assert "database_agent" in skipped


def test_cache_key_isolates_different_investigations() -> None:
    cache = ToolResultCache()
    k1 = cache.build_key(
        workspace_id="ws-1",
        project_id="proj-1",
        service_name="orders-api-sandbox",
        tool_name="get_slow_queries",
        args={"service": "orders-api-sandbox", "investigation_id": "CASE-1"},
        role="investigator",
    )
    k2 = cache.build_key(
        workspace_id="ws-1",
        project_id="proj-1",
        service_name="orders-api-sandbox",
        tool_name="get_slow_queries",
        args={"service": "orders-api-sandbox", "investigation_id": "CASE-2"},
        role="investigator",
    )
    assert k1 != k2
    cache.put(
        key=k1, workspace_id="ws-1", service_name="orders-api-sandbox", value={"seq_scan": True}
    )
    assert cache.get(key=k1) == {"seq_scan": True}
    assert cache.get(key=k2) is None


@pytest.mark.asyncio
async def test_langgraph_supervisor_and_validate_nodes_apply_optimization_policy() -> None:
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
        adaptive_routing_enabled=True,
        task_deduplication_enabled=True,
        evidence_caching_enabled=True,
        context_compression_enabled=True,
        early_stopping_enabled=True,
    )
    try:
        state = {
            "workspace_id": str(ws_id),
            "investigation_id": inv_id,
            "incident_id": str(uuid4()),
            "incident_title": "Checkout 502 downstream error",
            "incident_severity": "high",
            "affected_service": "orders-api-sandbox",
            "incident_summary": "orders-api-sandbox 502 error on checkout dependency",
            "execution_mode": "deterministic_test",
            "events": [],
            "errors": [],
        }
        planned = await supervisor_plan_node(state)
        assert planned["plan_version"] == 1
        assert any(et == "optimization.policy_applied" for et, _ in emitted)

        validated = await validate_tasks_node({**state, **planned})
        assert len(validated["pending_tasks"]) >= 1
        assert any(et == "optimization.dag_validated" for et, _ in emitted)
    finally:
        unregister_runtime_context(inv_id)
        _WORKSPACE_POLICIES.pop(str(ws_id), None)
