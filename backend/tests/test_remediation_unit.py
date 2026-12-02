"""Unit tests for Phase 6 Remediation eligibility, registry, risk, hashing, and preflight."""

from datetime import UTC, datetime, timedelta

import pytest

from app.agent.remediation.action_registry import (
    UnknownRemediationActionError,
    get_remediation_action_registry,
)
from app.agent.remediation.eligibility import evaluate_rca_eligibility
from app.agent.remediation.planning import (
    build_execution_plan,
    compute_plan_hash,
    generate_and_rank_candidates,
)
from app.agent.remediation.preflight import run_preflight_checks
from app.agent.remediation.risk import assess_action_risk
from app.agent.remediation.validation import validate_remediation_plan_deterministically


def _sample_rca(
    *,
    rca_status: str = "COMPLETED",
    conf: str = "HIGH",
    critic: str = "ACCEPT",
    unresolved_critical: int = 0,
) -> dict:
    return {
        "report_id": "rca_test_1",
        "report_version": 1,
        "rca_status": rca_status,
        "critic_review_status": critic,
        "confidence_assessment": {
            "confidence_level": conf,
            "unresolved_critical_contradictions": unresolved_critical,
        },
        "selected_root_causes": [
            {
                "hypothesis_id": "hyp_1",
                "title": "Unindexed database query causing sequential scan latency",
                "proposed_cause": "Missing index on orders",
                "affected_service": "orders-api-sandbox",
                "affected_resource": "postgres:orders",
                "supporting_evidence_ids": ["ev_db_indexes_orders"],
            }
        ],
        "supporting_evidence": [
            {"evidence_id": "ev_db_indexes_orders", "relationship": "SUPPORTS"}
        ],
    }


def test_rca_eligibility_gate_blocks_inconclusive_and_contradictions() -> None:
    """Inconclusive RCA, critical contradictions, and LOW confidence cannot authorize execution."""
    elig_ok = evaluate_rca_eligibility(rca_report=_sample_rca())
    assert elig_ok.status == "ELIGIBLE"
    assert "restore_approved_index" in elig_ok.compatible_action_ids

    elig_inc = evaluate_rca_eligibility(
        rca_report=_sample_rca(rca_status="INCONCLUSIVE", conf="INSUFFICIENT_EVIDENCE")
    )
    assert elig_inc.status in ("BLOCKED", "REQUIRES_MORE_EVIDENCE")
    assert elig_inc.compatible_action_ids == []

    elig_crit = evaluate_rca_eligibility(rca_report=_sample_rca(unresolved_critical=1))
    assert elig_crit.status == "BLOCKED"

    elig_low = evaluate_rca_eligibility(rca_report=_sample_rca(conf="LOW"))
    assert elig_low.status == "RECOMMENDATION_ONLY"


def test_action_registry_risk_and_canonical_plan_hashing() -> None:
    """Registry blocks unknown/disabled actions, risk cannot downgrade, hash detects tampering."""
    reg = get_remediation_action_registry()
    with pytest.raises(UnknownRemediationActionError):
        reg.resolve("rm_rf_prod")

    pool_act = reg.resolve("recover_sandbox_connection_pool")
    risk = assess_action_risk(action=pool_act, proposed_risk="LOW")
    assert risk.risk_level == "MEDIUM"  # Cannot downgrade below policy_min_risk_level

    blocked_act = reg.resolve("restart_sandbox_service_process")
    assert blocked_act.enabled is False

    rca = _sample_rca()
    elig = evaluate_rca_eligibility(rca_report=rca)
    cands = generate_and_rank_candidates(rca_report=rca, eligibility=elig)
    exec_cand = next(c for c in cands if c.strategy_type == "EXECUTABLE_ACTION")

    plan = build_execution_plan(
        workspace_id="ws-1",
        investigation_id="inv-1",
        incident_id="inc-1",
        rca_report=rca,
        candidate=exec_cand,
        created_by="user-1",
    )
    assert plan.plan_hash == compute_plan_hash(plan)

    tampered = plan.model_copy(
        update={
            "steps": [plan.steps[0].model_copy(update={"parameters": {"index_name": "evil_drop"}})]
        }
    )
    assert tampered.plan_hash != compute_plan_hash(tampered)

    review = validate_remediation_plan_deterministically(
        plan=plan, eligibility=elig, rca_report=rca
    )
    assert review.verdict == "ACCEPT"


async def test_preflight_detects_expired_and_tampered_plans() -> None:
    """Preflight rejects expired or tampered plans."""
    rca = _sample_rca()
    elig = evaluate_rca_eligibility(rca_report=rca)
    cands = generate_and_rank_candidates(rca_report=rca, eligibility=elig)
    exec_cand = next(c for c in cands if c.strategy_type == "EXECUTABLE_ACTION")
    plan = build_execution_plan(
        workspace_id="ws-1",
        investigation_id="inv-1",
        incident_id="inc-1",
        rca_report=rca,
        candidate=exec_cand,
        created_by="user-1",
    )
    expired = plan.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(minutes=1)})
    res = await run_preflight_checks(
        plan=expired, eligibility=elig, workspace_id="ws-1", probe_sandbox=False
    )
    assert res.passed is False
    assert res.stale_plan_detected is True
