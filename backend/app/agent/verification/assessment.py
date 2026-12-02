"""Deterministic recovery, regression, recurrence, rollback, and closure assessments."""

from typing import Any

from app.agent.verification.contracts import (
    BaselineSnapshot,
    IncidentResolutionRecommendation,
    MetricComparison,
    RecoveryAssessment,
    RecoveryAttribution,
    RecoveryClassification,
    RecurrenceAssessment,
    RegressionAssessment,
    RollbackRecommendation,
    VerificationCriterion,
    WorkloadComparability,
)
from app.core.config import get_settings


def build_metric_comparisons(
    *,
    healthy: BaselineSnapshot | None,
    degraded: BaselineSnapshot | None,
    post: BaselineSnapshot | None,
) -> list[MetricComparison]:
    """Build explicit before/after metric deltas without inventing missing data."""
    metrics = ("error_rate", "p95_latency_ms", "cpu_percent", "pool_utilization")
    comparisons: list[MetricComparison] = []
    for name in metrics:
        h_val = float(getattr(healthy, name)) if healthy else None
        d_val = float(getattr(degraded, name)) if degraded else None
        p_val = float(getattr(post, name)) if post else None
        delta = round(p_val - d_val, 4) if (p_val is not None and d_val is not None) else None
        comparisons.append(
            MetricComparison(
                metric_name=name,
                healthy_baseline=h_val,
                degraded_value=d_val,
                post_remediation_value=p_val,
                delta_from_degraded=delta,
            )
        )
    return comparisons


def detect_regressions(
    *,
    healthy: BaselineSnapshot | None,
    degraded: BaselineSnapshot | None,
    post: BaselineSnapshot | None,
    comparability: WorkloadComparability,
) -> RegressionAssessment:
    """Detect post-remediation regressions relative to baseline/degraded observations."""
    if post is None or not comparability.comparable:
        return RegressionAssessment(
            classification="INSUFFICIENT_EVIDENCE",
            note="Cannot rule out regressions without comparable post-remediation observations.",
        )

    detected: list[str] = []
    suspected: list[str] = []
    ref = healthy or degraded
    if ref:
        if post.error_rate > max(0.05, ref.error_rate + 0.03):
            detected.append(
                f"Error rate increased to {post.error_rate:.3f} (ref={ref.error_rate:.3f})"
            )
        if (
            post.p95_latency_ms > max(300.0, ref.p95_latency_ms * 1.5)
            and degraded
            and post.p95_latency_ms > degraded.p95_latency_ms
        ):
            detected.append(
                f"p95 latency regressed to {post.p95_latency_ms:.1f}ms (degraded={degraded.p95_latency_ms:.1f}ms)"
            )
        if post.cpu_percent > 85.0 and ref.cpu_percent < 70.0:
            suspected.append(f"CPU utilization elevated to {post.cpu_percent:.1f}%")
        if not post.inventory_healthy and (healthy and healthy.inventory_healthy):
            detected.append(
                "Downstream inventory-service-sandbox became unhealthy after remediation"
            )

    if detected:
        return RegressionAssessment(
            classification="CONFIRMED_REGRESSION",
            detected_regressions=detected,
            suspected_regressions=suspected,
            evidence_refs=post.evidence_refs,
            note="Confirmed post-remediation regression detected.",
        )
    if suspected:
        return RegressionAssessment(
            classification="SUSPECTED_REGRESSION",
            suspected_regressions=suspected,
            evidence_refs=post.evidence_refs,
            note="Suspected resource regression observed; continued monitoring advised.",
        )
    return RegressionAssessment(
        classification="NO_OBSERVED_REGRESSION",
        evidence_refs=post.evidence_refs,
        note="No regressions observed across monitored checks (does not guarantee absence of unmonitored regressions).",
    )


def detect_recurrence(
    *,
    post_windows: list[BaselineSnapshot],
    degraded: BaselineSnapshot | None,
) -> RecurrenceAssessment:
    """Detect temporary recovery followed by symptom reappearance across windows."""
    if len(post_windows) < 2:
        return RecurrenceAssessment(
            recurrence_detected=False,
            recurrence_type="NONE",
            details="Single observation window; sustained recurrence check incomplete.",
        )

    first, last = post_windows[0], post_windows[-1]
    if first.error_rate <= 0.02 and last.error_rate > 0.05:
        return RecurrenceAssessment(
            recurrence_detected=True,
            recurrence_type="CONFIRMED_RECURRENCE",
            details=(
                f"Transient recovery (err={first.error_rate:.3f}) followed by error recurrence "
                f"(err={last.error_rate:.3f})."
            ),
            evidence_refs=last.evidence_refs,
        )
    if first.p95_latency_ms <= 250.0 and last.p95_latency_ms > 400.0:
        return RecurrenceAssessment(
            recurrence_detected=True,
            recurrence_type="CONFIRMED_RECURRENCE",
            details=(
                f"Latency spiked back to {last.p95_latency_ms:.1f}ms after initial improvement "
                f"({first.p95_latency_ms:.1f}ms)."
            ),
            evidence_refs=last.evidence_refs,
        )
    if degraded and last.error_rate >= degraded.error_rate > 0.05:
        return RecurrenceAssessment(
            recurrence_detected=False,
            recurrence_type="UNRESOLVED_ORIGINAL",
            details="Original error signature persisted without recovery.",
            evidence_refs=last.evidence_refs,
        )
    return RecurrenceAssessment(
        recurrence_detected=False,
        recurrence_type="NONE",
        details="No symptom recurrence observed across verification windows.",
        evidence_refs=last.evidence_refs,
    )


def assess_recovery(
    *,
    remediation_report: dict[str, Any],
    criteria_results: list[VerificationCriterion],
    comparability: WorkloadComparability,
    regression: RegressionAssessment,
    recurrence: RecurrenceAssessment,
    stable_windows_passed: int,
    required_stable_windows: int,
) -> RecoveryAssessment:
    """Classify recovery strictly from deterministic criteria, comparability, and stability."""
    exec_obj = remediation_report.get("execution") or {}
    exec_status = str(exec_obj.get("status", ""))
    elig_status = str((remediation_report.get("eligibility") or {}).get("status", ""))
    post_check = exec_obj.get("post_check") or {}
    cleanup_flag = bool(
        remediation_report.get("evaluator_cleanup") or exec_obj.get("evaluator_cleanup")
    )
    human_flag = bool(
        remediation_report.get("human_remediated") or exec_obj.get("human_remediated")
    )
    critical_results = [c.result for c in criteria_results if c.critical]
    all_critical_pass = bool(critical_results) and all(r == "PASS" for r in critical_results)

    def _non_agent_attribution() -> RecoveryAttribution:
        if cleanup_flag:
            return "EVALUATOR_CLEANUP"
        if human_flag and all_critical_pass:
            return "HUMAN_REMEDIATED"
        if all_critical_pass:
            return "EXTERNAL_RECOVERY"
        return "RECOVERY_NOT_CONFIRMED"

    if (
        elig_status in ("BLOCKED", "REQUIRES_MORE_EVIDENCE")
        or not exec_obj
        or exec_status != "SUCCEEDED"
    ):
        attr = _non_agent_attribution()
        note = (
            "Symptoms cleared via evaluator cleanup or external recovery without approved agent execution."
            if attr in ("EVALUATOR_CLEANUP", "EXTERNAL_RECOVERY")
            else "Remediation was blocked or did not succeed; verification cannot confirm agent-driven recovery."
        )
        return RecoveryAssessment(
            classification="VERIFICATION_BLOCKED",
            recovery_attribution=attr,
            action_succeeded=False,
            postconditions_met=False,
            summary=note,
            limitations=["No succeeded approved agent remediation execution occurred."],
        )

    action_ok = exec_status == "SUCCEEDED"
    post_ok = bool(post_check.get("postconditions_met"))

    if regression.classification == "CONFIRMED_REGRESSION":
        return RecoveryAssessment(
            classification="REGRESSION_DETECTED",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            action_succeeded=action_ok,
            postconditions_met=post_ok,
            stable_windows_passed=stable_windows_passed,
            required_stable_windows=required_stable_windows,
            summary="Post-remediation regression confirmed.",
            limitations=regression.detected_regressions,
        )

    if recurrence.recurrence_detected:
        return RecoveryAssessment(
            classification="NOT_RECOVERED",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            action_succeeded=action_ok,
            postconditions_met=post_ok,
            stable_windows_passed=stable_windows_passed,
            required_stable_windows=required_stable_windows,
            summary=recurrence.details,
            limitations=["Incident symptoms recurred after initial improvement."],
        )

    if any(r == "FAIL" for r in critical_results):
        any_pass = any(r == "PASS" for r in critical_results)
        cls: RecoveryClassification = "PARTIALLY_RECOVERED" if any_pass else "NOT_RECOVERED"
        return RecoveryAssessment(
            classification=cls,
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            action_succeeded=action_ok,
            postconditions_met=post_ok,
            improvement_observed=any_pass,
            stable_windows_passed=stable_windows_passed,
            required_stable_windows=required_stable_windows,
            summary="One or more critical verification criteria failed.",
            limitations=[
                c.explanation for c in criteria_results if c.critical and c.result == "FAIL"
            ],
        )

    if not comparability.comparable or any(
        r in ("INSUFFICIENT_DATA", "UNAVAILABLE") for r in critical_results
    ):
        return RecoveryAssessment(
            classification="INSUFFICIENT_EVIDENCE",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            action_succeeded=action_ok,
            postconditions_met=post_ok,
            stable_windows_passed=stable_windows_passed,
            required_stable_windows=required_stable_windows,
            summary="Cannot confirm recovery due to insufficient or incomparable workload evidence.",
            limitations=[comparability.reason]
            + [
                c.explanation
                for c in criteria_results
                if c.result in ("INSUFFICIENT_DATA", "UNAVAILABLE")
            ],
        )

    if stable_windows_passed < required_stable_windows:
        return RecoveryAssessment(
            classification="PARTIALLY_RECOVERED",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            action_succeeded=action_ok,
            postconditions_met=post_ok,
            improvement_observed=True,
            sustained_recovery_verified=False,
            stable_windows_passed=stable_windows_passed,
            required_stable_windows=required_stable_windows,
            summary=(
                f"Initial improvement observed, but only {stable_windows_passed}/"
                f"{required_stable_windows} stable windows passed."
            ),
            limitations=["Sustained recovery requires consecutive stable observation windows."],
        )

    final_attr: RecoveryAttribution = (
        "EVALUATOR_CLEANUP"
        if cleanup_flag
        else ("HUMAN_REMEDIATED" if human_flag else "AGENT_REMEDIATED")
    )
    return RecoveryAssessment(
        classification="VERIFIED_RECOVERED",
        recovery_attribution=final_attr,
        action_succeeded=action_ok,
        postconditions_met=post_ok,
        improvement_observed=True,
        sustained_recovery_verified=True,
        stable_windows_passed=stable_windows_passed,
        required_stable_windows=required_stable_windows,
        summary="All critical verification criteria passed across consecutive comparable windows.",
    )


def recommend_rollback(
    *,
    remediation_report: dict[str, Any],
    recovery: RecoveryAssessment,
    criteria_results: list[VerificationCriterion],
) -> RollbackRecommendation:
    """Recommend rollback via Phase 6 approval policy when regression or failure occurs."""
    exec_obj = remediation_report.get("execution") or {}
    plan_obj = remediation_report.get("plan") or {}
    exec_id = str(exec_obj.get("execution_id", ""))
    failed = [c.criterion_id for c in criteria_results if c.result == "FAIL"]
    rb_steps = [
        str(r.get("rollback_action_id", "")) for r in (plan_obj.get("rollback_steps") or [])
    ]

    if recovery.classification in ("REGRESSION_DETECTED", "NOT_RECOVERED") and exec_id:
        return RollbackRecommendation(
            recommended=True,
            reason=f"Verification classified outcome as {recovery.classification}.",
            execution_id=exec_id,
            failed_criteria=failed,
            available_rollback_actions=rb_steps,
            requires_human_approval=True,
            limitations=list(plan_obj.get("rollback_limitations") or []),
        )
    return RollbackRecommendation(
        recommended=False,
        execution_id=exec_id,
        available_rollback_actions=rb_steps,
        requires_human_approval=True,
    )


def evaluate_incident_closure(
    *,
    recovery: RecoveryAssessment,
    regression: RegressionAssessment,
    critic_verdict: str,
) -> IncidentResolutionRecommendation:
    """Evaluate deterministic incident closure eligibility (defaults to human confirmation)."""
    cfg = get_settings()
    blocking: list[str] = []
    if recovery.classification != "VERIFIED_RECOVERED":
        blocking.append(f"Recovery status is '{recovery.classification}', not VERIFIED_RECOVERED")
    if regression.classification == "CONFIRMED_REGRESSION":
        blocking.append("Unresolved confirmed regression detected")
    if critic_verdict != "ACCEPT":
        blocking.append(f"Verification Critic verdict is '{critic_verdict}'")

    if blocking:
        status = (
            "ESCALATED"
            if recovery.classification in ("REGRESSION_DETECTED", "NOT_RECOVERED")
            else "VERIFYING"
        )
        return IncidentResolutionRecommendation(
            eligible_for_closure=False,
            recommended_incident_status=status,
            requires_human_confirmation=cfg.require_human_incident_closure,
            blocking_reasons=blocking,
        )

    return IncidentResolutionRecommendation(
        eligible_for_closure=True,
        recommended_incident_status="RESOLUTION_RECOMMENDED",
        requires_human_confirmation=cfg.require_human_incident_closure,
        blocking_reasons=[],
    )
