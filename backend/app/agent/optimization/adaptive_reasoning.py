"""Adaptive multi-round triage, hypothesis-driven follow-up, and sufficiency v2."""

from typing import Any

from pydantic import BaseModel, Field

from app.agent.optimization.contracts import (
    EvidenceSufficiencyAssessment,
    SufficiencyOutcome,
)


class HypothesisGap(BaseModel):
    """Information-gain estimate for a follow-up specialist task."""

    hypothesis: str
    missing_evidence: str
    target_agent_id: str
    information_gain_score: float
    rationale: str


class PlanRevisionRecord(BaseModel):
    """Auditable versioned investigation plan revision."""

    plan_version: int
    trigger: str
    new_evidence_count: int
    added_agents: list[str] = Field(default_factory=list)
    remaining_budget_ratio: float
    rationale: str


def rank_followup_by_information_gain(
    *,
    observed_metrics: dict[str, Any],
    already_invoked: set[str],
    has_root_cause_signal: bool,
    contradictions_count: int,
) -> list[HypothesisGap]:
    """Rank uninvoked specialists by expected uncertainty reduction (heuristic, not calibrated prob)."""
    if has_root_cause_signal and contradictions_count == 0:
        return []

    gaps: list[HypothesisGap] = []
    err_rate = float(observed_metrics.get("error_rate", 0.0) or 0.0)
    p95_ms = float(observed_metrics.get("p95_latency_ms", 0.0) or 0.0)

    if "service_agent" not in already_invoked:
        ig = 0.90 if err_rate >= 0.05 else 0.65
        gaps.append(
            HypothesisGap(
                hypothesis="downstream_dependency_or_health_failure",
                missing_evidence="health_and_traces",
                target_agent_id="service_agent",
                information_gain_score=ig,
                rationale=f"Elevated error_rate={err_rate} or unverified dependency health.",
            )
        )
    if "database_agent" not in already_invoked:
        ig = 0.88 if p95_ms >= 200.0 else 0.70
        gaps.append(
            HypothesisGap(
                hypothesis="database_query_or_pool_bottleneck",
                missing_evidence="slow_queries_and_pool",
                target_agent_id="database_agent",
                information_gain_score=ig,
                rationale=f"Elevated p95_latency_ms={p95_ms} or unverified DB state.",
            )
        )
    if "log_agent" not in already_invoked:
        gaps.append(
            HypothesisGap(
                hypothesis="application_exception_or_error_signature",
                missing_evidence="service_logs",
                target_agent_id="log_agent",
                information_gain_score=0.82 if err_rate > 0 else 0.60,
                rationale="Inspect structured application error logs.",
            )
        )
    if "code_agent" not in already_invoked:
        gaps.append(
            HypothesisGap(
                hypothesis="recent_deployment_or_code_regression",
                missing_evidence="recent_commits",
                target_agent_id="code_agent",
                information_gain_score=0.55,
                rationale="Check recent deployments/commits if fault remains unexplained.",
            )
        )
    if "metrics_agent" not in already_invoked:
        gaps.append(
            HypothesisGap(
                hypothesis="cpu_or_resource_saturation",
                missing_evidence="system_metrics",
                target_agent_id="metrics_agent",
                information_gain_score=0.75,
                rationale="Verify process CPU/memory saturation.",
            )
        )

    gaps.sort(key=lambda g: g.information_gain_score, reverse=True)
    return gaps


def assess_evidence_sufficiency_v2(
    *,
    evidence_count: int,
    independent_groups_count: int,
    has_root_cause_signal: bool,
    all_healthy_confirmed: bool,
    contradictions_count: int,
    remaining_budget_ratio: float,
) -> EvidenceSufficiencyAssessment:
    """Assess sufficiency from relevance, hypothesis coverage, and contradictions (not group count alone)."""
    if remaining_budget_ratio <= 0.0:
        outcome: SufficiencyOutcome = "BUDGET_EXHAUSTED"
        stop = True
        reason = "Budget exhausted; proceed to synthesis."
    elif contradictions_count > 0:
        outcome = "CONTRADICTORY"
        stop = False
        reason = "Unresolved contradictions detected; follow-up required."
    elif evidence_count == 0:
        outcome = "NEEDS_MORE_EVIDENCE"
        stop = False
        reason = "No verified evidence collected yet."
    elif all_healthy_confirmed:
        outcome = "SUFFICIENT"
        stop = True
        reason = "System confirmed healthy across baseline telemetry."
    elif has_root_cause_signal and independent_groups_count >= 2:
        outcome = "SUFFICIENT"
        stop = True
        reason = "Actionable root-cause signal grounded in multiple independent sources."
    else:
        outcome = "NEEDS_MORE_EVIDENCE"
        stop = False
        reason = "Leading hypothesis lacks decisive root-cause evidence; escalating follow-up."

    return EvidenceSufficiencyAssessment(
        outcome=outcome,
        evidence_count=evidence_count,
        independent_groups_count=independent_groups_count,
        contradictions_count=contradictions_count,
        remaining_budget_ratio=round(remaining_budget_ratio, 4),
        should_stop_collecting=stop,
        reason=reason,
    )
