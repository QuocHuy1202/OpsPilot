"""Unit tests for Phase 7 Verification criteria, comparability, regression, and closure."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.agent.verification.contracts import BaselineSnapshot, VerificationRequest
from app.agent.workers.verification_agent import run_verification_workflow


def _snap(
    *,
    period: str = "POST_REMEDIATION",
    req: int = 100,
    err: float = 0.0,
    p95: float = 20.0,
    healthy: bool = True,
    ready: bool = True,
    index_valid: bool = True,
) -> BaselineSnapshot:
    now = datetime.now(UTC)
    return BaselineSnapshot(
        period=period,  # type: ignore[arg-type]
        start_time_utc=now - timedelta(seconds=30),
        end_time_utc=now,
        request_count=req,
        sample_count=req,
        error_rate=err,
        p95_latency_ms=p95,
        orders_healthy=healthy,
        orders_ready=ready,
        inventory_healthy=True,
        index_valid=index_valid,
        evidence_refs=["ev_1"],
    )


def _rem_report(*, status: str = "SUCCEEDED", blocked: bool = False) -> dict:
    if blocked:
        return {"eligibility": {"status": "BLOCKED"}, "execution": None}
    return {
        "eligibility": {"status": "ELIGIBLE"},
        "plan": {
            "steps": [{"action_id": "restore_approved_index"}],
            "rollback_steps": [{"rollback_action_id": "drop_restored_index"}],
        },
        "execution": {
            "execution_id": "exec_1",
            "status": status,
            "post_check": {"outcome": "POSTCONDITIONS_MET", "postconditions_met": True},
        },
    }


async def test_sustained_recovery_vs_partial_and_incomparable_workload() -> None:
    """2 consecutive comparable windows -> VERIFIED_RECOVERED; light workload -> INSUFFICIENT_EVIDENCE."""
    degraded = _snap(period="DEGRADED_INCIDENT", req=100, err=0.0, p95=600.0, index_valid=False)
    win1 = _snap(req=100, err=0.0, p95=18.0)
    win2 = _snap(req=100, err=0.0, p95=19.0)

    rep_ok = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(),
            degraded_baseline=degraded,
            post_observations=[win1, win2],
        ),
        min_samples=20,
        required_stable_windows=2,
    )
    assert rep_ok.recovery.classification == "VERIFIED_RECOVERED"
    assert rep_ok.resolution_recommendation.eligible_for_closure is True
    assert rep_ok.resolution_recommendation.requires_human_confirmation is True

    # Only 1 window when 2 required -> PARTIALLY_RECOVERED
    rep_partial = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(),
            degraded_baseline=degraded,
            post_observations=[win1],
        ),
        min_samples=20,
        required_stable_windows=2,
    )
    assert rep_partial.recovery.classification == "PARTIALLY_RECOVERED"
    assert rep_partial.resolution_recommendation.eligible_for_closure is False

    # Lighter traffic (15 reqs vs 100) -> incomparable workload -> INSUFFICIENT_EVIDENCE
    light = _snap(req=15, err=0.0, p95=10.0)
    rep_light = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(),
            degraded_baseline=degraded,
            post_observations=[light],
        ),
        min_samples=20,
        required_stable_windows=1,
    )
    assert rep_light.workload_comparability.comparable is False
    assert rep_light.recovery.classification == "INSUFFICIENT_EVIDENCE"


async def test_regression_recurrence_and_blocked_remediation() -> None:
    """Regressions recommend rollback; recurrence marks NOT_RECOVERED; blocked stays VERIFICATION_BLOCKED."""
    degraded = _snap(period="DEGRADED_INCIDENT", req=100, err=0.02, p95=300.0)
    regressed = _snap(req=100, err=0.25, p95=450.0)

    rep_reg = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(),
            degraded_baseline=degraded,
            post_observations=[regressed],
        ),
        min_samples=20,
        required_stable_windows=1,
    )
    assert rep_reg.recovery.classification == "REGRESSION_DETECTED"
    assert rep_reg.rollback_recommendation.recommended is True
    assert rep_reg.resolution_recommendation.eligible_for_closure is False

    # Temporary improvement followed by recurrence
    w_good = _snap(req=100, err=0.0, p95=20.0)
    w_recur = _snap(req=100, err=0.15, p95=500.0)
    rep_rec = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(),
            degraded_baseline=degraded,
            post_observations=[w_good, w_recur],
        ),
        min_samples=20,
        required_stable_windows=2,
    )
    assert rep_rec.recurrence.recurrence_detected is True
    assert rep_rec.recovery.classification in ("NOT_RECOVERED", "REGRESSION_DETECTED")

    # Blocked remediation cannot verify recovery
    rep_blk = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=uuid4(),
            investigation_id=uuid4(),
            incident_id=uuid4(),
            rca_report={"report_id": "rca_1"},
            remediation_report=_rem_report(blocked=True),
            degraded_baseline=degraded,
            post_observations=[w_good],
        ),
        min_samples=20,
        required_stable_windows=1,
    )
    assert rep_blk.recovery.classification == "VERIFICATION_BLOCKED"
