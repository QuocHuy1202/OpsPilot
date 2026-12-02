"""Remediation Agent worker implementing RemediationAgentInterface."""

import time
from typing import Any
from uuid import UUID

from opentelemetry import trace

from app.agent.contracts import RemediationAgentInterface
from app.agent.remediation.contracts import (
    ExecutionPlan,
    RemediationCandidate,
    RemediationEligibilityResult,
    RemediationPlanReviewResult,
)
from app.agent.remediation.eligibility import evaluate_rca_eligibility
from app.agent.remediation.planning import (
    build_execution_plan,
    generate_and_rank_candidates,
)
from app.agent.remediation.validation import validate_remediation_plan_deterministically
from app.observability.metrics import AGENT_DURATION_SECONDS, AGENT_INVOCATIONS_TOTAL

_TRACER = trace.get_tracer("opspilot.agent.remediation")


class RemediationAgent(RemediationAgentInterface):
    """Phase 6 Remediation Agent implementing RemediationAgentInterface (planning only)."""

    async def propose_remediation(
        self,
        *,
        investigation_id: UUID,
        root_cause: dict[str, Any],
    ) -> dict[str, Any]:
        """Protocol method for approval-gated remediation planning."""
        eligibility = evaluate_rca_eligibility(rca_report=root_cause)
        candidates = generate_and_rank_candidates(
            rca_report=root_cause,
            eligibility=eligibility,
        )
        return {
            "investigation_id": str(investigation_id),
            "eligibility": eligibility.model_dump(mode="json"),
            "candidates": [c.model_dump(mode="json") for c in candidates],
        }


async def run_remediation_planning(
    *,
    workspace_id: str,
    investigation_id: str,
    incident_id: str,
    rca_report: dict[str, Any],
    rca_review: dict[str, Any] | None,
    requested_by: str,
    plan_version: int = 1,
    ttl_seconds: int = 900,
) -> tuple[
    RemediationEligibilityResult,
    list[RemediationCandidate],
    RemediationCandidate | None,
    ExecutionPlan | None,
    RemediationPlanReviewResult | None,
]:
    """Run deterministic eligibility gate, candidate generation, plan construction, and Critic review."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="remediation_agent").inc()

    with _TRACER.start_as_current_span("agent.remediation.plan") as span:
        span.set_attribute("investigation.id", investigation_id)
        eligibility = evaluate_rca_eligibility(rca_report=rca_report, rca_review=rca_review)
        candidates = generate_and_rank_candidates(
            rca_report=rca_report,
            eligibility=eligibility,
        )
        executable = next(
            (c for c in candidates if c.strategy_type == "EXECUTABLE_ACTION" and c.available),
            None,
        )
        plan: ExecutionPlan | None = None
        review: RemediationPlanReviewResult | None = None
        if eligibility.status == "ELIGIBLE" and executable is not None:
            plan = build_execution_plan(
                workspace_id=workspace_id,
                investigation_id=investigation_id,
                incident_id=incident_id,
                rca_report=rca_report,
                candidate=executable,
                created_by=requested_by,
                plan_version=plan_version,
                ttl_seconds=ttl_seconds,
            )
            review = validate_remediation_plan_deterministically(
                plan=plan,
                eligibility=eligibility,
                rca_report=rca_report,
            )

    AGENT_DURATION_SECONDS.labels(agent_id="remediation_agent").observe(time.perf_counter() - t0)
    return eligibility, candidates, executable, plan, review
