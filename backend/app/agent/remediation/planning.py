"""Candidate generation, ranking, canonical plan hashing, and immutable plan construction."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.agent.remediation.action_registry import get_remediation_action_registry
from app.agent.remediation.contracts import (
    ActionInvocation,
    ExecutionPlan,
    RemediationCandidate,
    RemediationEligibilityResult,
    RiskAssessment,
    RollbackAction,
)
from app.agent.remediation.risk import assess_action_risk


def compute_plan_hash(plan: ExecutionPlan) -> str:
    """Compute canonical SHA-256 hash bound to all security-relevant plan contents."""
    canonical_payload = {
        "plan_id": plan.plan_id,
        "plan_version": plan.plan_version,
        "workspace_id": plan.workspace_id,
        "investigation_id": plan.investigation_id,
        "incident_id": plan.incident_id,
        "rca_report_id": plan.rca_report_id,
        "rca_report_version": plan.rca_report_version,
        "selected_candidate_id": plan.selected_candidate_id,
        "target_environment": plan.target_environment,
        "target_resources": plan.target_resources,
        "steps": [s.model_dump(mode="json") for s in plan.steps],
        "preconditions": [p.model_dump(mode="json") for p in plan.preconditions],
        "expected_postconditions": [
            p.model_dump(mode="json") for p in plan.expected_postconditions
        ],
        "risk_level": plan.risk_assessment.risk_level,
        "rollback_possible": plan.rollback_possible,
        "rollback_steps": [r.model_dump(mode="json") for r in plan.rollback_steps],
        "expires_at": plan.expires_at.isoformat(),
        "policy_version": plan.policy_version,
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def generate_and_rank_candidates(
    *,
    rca_report: dict[str, Any],
    eligibility: RemediationEligibilityResult,
    max_candidates: int = 3,
) -> list[RemediationCandidate]:
    """Generate and rank remediation candidates plus non-execution alternatives."""
    reg = get_remediation_action_registry()
    selected = list(rca_report.get("selected_root_causes") or [])
    top = selected[0] if selected else {}
    hyp_id = str(top.get("hypothesis_id", ""))
    ev_refs = list(top.get("supporting_evidence_ids") or [])[:5]
    conf_level = str((rca_report.get("confidence_assessment") or {}).get("confidence_level", "LOW"))

    candidates: list[RemediationCandidate] = []
    if eligibility.status == "ELIGIBLE":
        for action_id in eligibility.compatible_action_ids:
            action = reg.resolve(action_id)
            risk = assess_action_risk(action=action, confidence_level=conf_level)
            params: dict[str, Any] = {}
            target = action.supported_resource_types[0]
            if action_id == "restore_approved_index":
                params = {"index_name": "ix_orders_customer_id_created_at"}
            elif action_id == "restore_approved_application_implementation":
                params = {"target_mode": "optimized_v1"}

            score = 80.0
            if risk.risk_level == "LOW":
                score += 10.0
            if action.reversible:
                score += 5.0
            if not action.enabled:
                score = 0.0

            candidates.append(
                RemediationCandidate(
                    candidate_id=f"cand_{uuid4().hex[:8]}",
                    title=f"Execute {action.action_id}",
                    description=action.description,
                    strategy_type="EXECUTABLE_ACTION",
                    target_resource=target,
                    related_hypothesis_id=hyp_id,
                    evidence_refs=ev_refs,
                    proposed_action_ids=[action_id],
                    action_parameters=params,
                    expected_benefits=[f"Addresses supported cause on {target}"],
                    expected_operational_impact=risk.service_interruption,
                    risk_assessment=risk,
                    preconditions=action.preconditions,
                    rollback_feasible=action.reversible,
                    limitations=[action.rollback_limitation] if action.rollback_limitation else [],
                    estimated_duration_seconds=action.timeout_seconds,
                    rank_score=min(100.0, score),
                    ranking_explanation="Smallest safe allowlisted action aligned with RCA evidence.",
                    available=action.enabled and not risk.blocked_by_policy,
                )
            )

    # Always include non-execution alternative
    candidates.append(
        RemediationCandidate(
            candidate_id=f"cand_{uuid4().hex[:8]}",
            title="Monitor and Escalate to Human Operator",
            description="Do not mutate sandbox resources; monitor telemetry and escalate findings.",
            strategy_type="MONITOR_ONLY" if eligibility.status == "ELIGIBLE" else "ESCALATE",
            target_resource=str(top.get("affected_service", "orders-api-sandbox")),
            related_hypothesis_id=hyp_id,
            evidence_refs=ev_refs,
            proposed_action_ids=[],
            expected_benefits=["Zero mutation risk"],
            expected_operational_impact="None",
            risk_assessment=RiskAssessment(
                risk_level="LOW",
                policy_min_risk_level="LOW",
                data_modification_risk="NONE",
                data_loss_risk="NONE",
                locking_behavior="NONE",
                rollback_available=True,
                service_interruption="None",
                rationale="Read-only monitoring / escalation strategy.",
            ),
            rollback_feasible=True,
            rank_score=40.0 if eligibility.status == "ELIGIBLE" else 90.0,
            ranking_explanation="Safe non-execution alternative.",
            available=True,
        )
    )
    candidates.sort(key=lambda c: c.rank_score, reverse=True)
    return candidates[:max_candidates]


def build_execution_plan(
    *,
    workspace_id: str,
    investigation_id: str,
    incident_id: str,
    rca_report: dict[str, Any],
    candidate: RemediationCandidate,
    created_by: str,
    plan_version: int = 1,
    ttl_seconds: int = 900,
) -> ExecutionPlan:
    """Build an immutable, hash-bound ExecutionPlan from a selected executable candidate."""
    reg = get_remediation_action_registry()
    steps: list[ActionInvocation] = []
    rollback_steps: list[RollbackAction] = []
    preconditions = list(candidate.preconditions)
    postconditions = []
    rollback_limitations = list(candidate.limitations)

    for idx, aid in enumerate(candidate.proposed_action_ids, start=1):
        action = reg.resolve(aid)
        steps.append(
            ActionInvocation(
                step_index=idx,
                action_id=aid,
                target_resource=candidate.target_resource,
                parameters=candidate.action_parameters,
                timeout_seconds=action.timeout_seconds,
            )
        )
        postconditions.extend(action.postconditions)
        if action.reversible and action.rollback_action_id:
            rollback_steps.append(
                RollbackAction(
                    step_index=idx,
                    rollback_action_id=action.rollback_action_id,
                    target_resource=candidate.target_resource,
                    parameters=candidate.action_parameters,
                    timeout_seconds=action.timeout_seconds,
                )
            )

    now = datetime.now(UTC)
    plan = ExecutionPlan(
        plan_id=f"plan_{uuid4().hex[:12]}",
        plan_version=plan_version,
        workspace_id=workspace_id,
        investigation_id=investigation_id,
        incident_id=incident_id,
        rca_report_id=str(rca_report.get("report_id", "")),
        rca_report_version=int(rca_report.get("report_version") or 1),
        selected_candidate_id=candidate.candidate_id,
        target_resources=[candidate.target_resource],
        plan_objective=candidate.title,
        steps=steps,
        preconditions=preconditions,
        expected_postconditions=postconditions,
        risk_assessment=candidate.risk_assessment,
        expected_operational_impact=candidate.expected_operational_impact,
        rollback_possible=bool(rollback_steps),
        rollback_steps=rollback_steps,
        rollback_limitations=rollback_limitations,
        manual_recovery_instructions=[
            "If automated rollback fails, inspect sandbox-executor logs and reset sandbox via authorized operator."
        ],
        expires_at=now + timedelta(seconds=ttl_seconds),
        created_by=created_by,
        created_at=now,
        status="READY_FOR_APPROVAL",
    )
    return plan.model_copy(update={"plan_hash": compute_plan_hash(plan)})
