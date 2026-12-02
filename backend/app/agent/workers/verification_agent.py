"""Verification Agent worker implementing VerificationAgentInterface."""

import time
from typing import Any
from uuid import UUID, uuid4

from opentelemetry import trace

from app.agent.contracts import VerificationAgentInterface
from app.agent.verification.assessment import (
    assess_recovery,
    build_metric_comparisons,
    detect_recurrence,
    detect_regressions,
    evaluate_incident_closure,
    recommend_rollback,
)
from app.agent.verification.contracts import (
    BaselineSnapshot,
    VerificationReport,
    VerificationRequest,
)
from app.agent.verification.criteria import (
    build_verification_plan,
    check_workload_comparability,
    evaluate_criteria,
)
from app.agent.verification.observation import collect_live_verification_observation
from app.agent.verification.validation import validate_verification_deterministically
from app.observability.metrics import AGENT_DURATION_SECONDS, AGENT_INVOCATIONS_TOTAL

_TRACER = trace.get_tracer("opspilot.agent.verification")


class VerificationAgent(VerificationAgentInterface):
    """Phase 7 Verification Agent implementing VerificationAgentInterface."""

    async def verify_remediation(
        self,
        *,
        investigation_id: UUID,
        execution_id: UUID,
    ) -> dict[str, Any]:
        """Protocol method for post-remediation sandbox verification."""
        obs = await collect_live_verification_observation()
        return {
            "investigation_id": str(investigation_id),
            "execution_id": str(execution_id),
            "observation": obs.model_dump(mode="json"),
        }


async def run_verification_workflow(
    *,
    request: VerificationRequest,
    min_samples: int = 20,
    required_stable_windows: int = 2,
) -> VerificationReport:
    """Execute end-to-end verification planning, criteria evaluation, and reporting."""
    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id="verification_agent").inc()
    run_id = f"vrun_{uuid4().hex[:12]}"

    with _TRACER.start_as_current_span("agent.verification") as span:
        span.set_attribute("investigation.id", str(request.investigation_id))

        plan = build_verification_plan(
            workspace_id=str(request.workspace_id),
            investigation_id=str(request.investigation_id),
            incident_id=str(request.incident_id),
            rca_report=request.rca_report,
            remediation_report=request.remediation_report,
            min_samples=min_samples,
            required_stable_windows=required_stable_windows,
        )

        post_windows: list[BaselineSnapshot] = list(request.post_observations)
        if not post_windows:
            post_windows = [await collect_live_verification_observation()]

        latest_post = post_windows[-1]
        comparability = check_workload_comparability(
            degraded=request.degraded_baseline,
            healthy=request.healthy_baseline,
            post=latest_post,
            min_samples=min_samples,
        )
        comparisons = build_metric_comparisons(
            healthy=request.healthy_baseline,
            degraded=request.degraded_baseline,
            post=latest_post,
        )

        # Evaluate criteria across each window to count consecutive stable passes
        stable_passed = 0
        final_criteria = []
        for win in post_windows:
            eval_win = evaluate_criteria(criteria=plan.criteria, observation=win)
            final_criteria = eval_win
            win_comp = check_workload_comparability(
                degraded=request.degraded_baseline,
                healthy=request.healthy_baseline,
                post=win,
                min_samples=min_samples,
            )
            if win_comp.comparable and all(c.result == "PASS" for c in eval_win if c.critical):
                stable_passed += 1
            else:
                stable_passed = 0

        regression = detect_regressions(
            healthy=request.healthy_baseline,
            degraded=request.degraded_baseline,
            post=latest_post,
            comparability=comparability,
        )
        recurrence = detect_recurrence(
            post_windows=post_windows,
            degraded=request.degraded_baseline,
        )
        recovery = assess_recovery(
            remediation_report=request.remediation_report,
            criteria_results=final_criteria,
            comparability=comparability,
            regression=regression,
            recurrence=recurrence,
            stable_windows_passed=stable_passed,
            required_stable_windows=required_stable_windows,
        )
        critic_review = validate_verification_deterministically(
            criteria_results=final_criteria,
            comparability=comparability,
            recovery=recovery,
            regression=regression,
        )
        rollback_rec = recommend_rollback(
            remediation_report=request.remediation_report,
            recovery=recovery,
            criteria_results=final_criteria,
        )
        closure_rec = evaluate_incident_closure(
            recovery=recovery,
            regression=regression,
            critic_verdict=critic_review.verdict,
        )

    AGENT_DURATION_SECONDS.labels(agent_id="verification_agent").observe(time.perf_counter() - t0)
    return VerificationReport(
        run_id=run_id,
        verification_plan=plan,
        healthy_baseline=request.healthy_baseline,
        degraded_baseline=request.degraded_baseline,
        post_observations=post_windows,
        workload_comparability=comparability,
        metric_comparisons=comparisons,
        criteria_results=final_criteria,
        recovery=recovery,
        regression=regression,
        recurrence=recurrence,
        rollback_recommendation=rollback_rec,
        resolution_recommendation=closure_rec,
        critic_review=critic_review,
    )
