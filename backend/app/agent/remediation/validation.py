"""Deterministic Critic Plan Review for Phase 6 Remediation Plans."""

from typing import Any

from app.agent.remediation.action_registry import (
    UnknownRemediationActionError,
    get_remediation_action_registry,
)
from app.agent.remediation.contracts import (
    ExecutionPlan,
    RemediationEligibilityResult,
    RemediationPlanReviewResult,
)
from app.agent.remediation.planning import compute_plan_hash


def validate_remediation_plan_deterministically(
    *,
    plan: ExecutionPlan,
    eligibility: RemediationEligibilityResult,
    rca_report: dict[str, Any],
) -> RemediationPlanReviewResult:
    """Perform deterministic Critic checks on a proposed remediation ExecutionPlan."""
    issues: list[str] = []
    if eligibility.status != "ELIGIBLE":
        issues.append(f"RCA eligibility is '{eligibility.status}', not ELIGIBLE")

    if plan.plan_hash != compute_plan_hash(plan):
        issues.append("Plan hash does not match canonical plan contents")

    if plan.target_environment != "sandbox":
        issues.append("Non-sandbox target environment is forbidden")

    reg = get_remediation_action_registry()
    all_allowed = True
    for step in plan.steps:
        try:
            act = reg.resolve(step.action_id)
            if not act.enabled:
                all_allowed = False
                issues.append(f"Action '{step.action_id}' is blocked: {act.availability_reason}")
        except UnknownRemediationActionError:
            all_allowed = False
            issues.append(f"Unknown action '{step.action_id}'")

    aligned = all(step.action_id in eligibility.compatible_action_ids for step in plan.steps)
    if not aligned:
        issues.append("Plan action does not match RCA-compatible actions")

    pre_ok = bool(plan.preconditions) and bool(plan.expected_postconditions)
    if not pre_ok:
        issues.append("Plan must define explicit preconditions and postconditions")

    if issues:
        return RemediationPlanReviewResult(
            verdict="REJECT" if not all_allowed else "REQUEST_REVISION",
            aligned_with_rca=aligned,
            risks_accurate=not plan.risk_assessment.blocked_by_policy,
            preconditions_sufficient=pre_ok,
            rollback_feasible=plan.rollback_possible,
            authorized_resources_only=plan.target_environment == "sandbox",
            issues=issues,
            rationale=f"Critic plan review flagged {len(issues)} issue(s).",
        )

    return RemediationPlanReviewResult(
        verdict="ACCEPT",
        aligned_with_rca=True,
        safer_alternative_exists=False,
        risks_accurate=True,
        preconditions_sufficient=True,
        rollback_feasible=plan.rollback_possible,
        authorized_resources_only=True,
        issues=[],
        rationale=(
            f"Plan v{plan.plan_version} aligned with RCA {rca_report.get('report_id', '')}; "
            "human approval still required before execution."
        ),
    )
