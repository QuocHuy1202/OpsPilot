"""Structured Root Cause Analysis report builder and Phase 6 handoff contract."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.agent.rca.contracts import (
    RCACriticVerdict,
    RCAStatus,
    RemediationHandoff,
    RootCauseAnalysisResult,
    RootCauseReport,
)


def build_root_cause_report(
    *,
    investigation_id: str,
    incident_id: str,
    report_version: int,
    incident_context: dict[str, Any],
    rca_result: RootCauseAnalysisResult,
    critic_verdict: RCACriticVerdict,
    duration_seconds: float,
    tool_usage: int,
    token_usage: dict[str, int],
    estimated_cost_usd: float,
    termination_reason: str,
) -> RootCauseReport:
    """Assemble an immutable, evidence-grounded RootCauseReport with Phase 6 handoff."""
    top_hyp = rca_result.selected_root_causes[0] if rca_result.selected_root_causes else None
    affected_services = sorted(
        {
            h.affected_service
            for h in rca_result.hypotheses
            if h.affected_service and h.affected_service != "unknown"
        }
    )
    observed_symptoms = [
        str(incident_context.get("title") or ""),
        str(incident_context.get("description") or ""),
    ]
    observed_symptoms = [s for s in observed_symptoms if s]

    supporting = [lk for lk in rca_result.hypothesis_evidence if lk.relationship == "SUPPORTS"]
    opposing = [lk for lk in rca_result.hypothesis_evidence if lk.relationship == "CONTRADICTS"]
    alternatives = [
        h for h in rca_result.hypotheses if not top_hyp or h.hypothesis_id != top_hyp.hypothesis_id
    ]

    data_limitations = list(rca_result.confidence_assessment.limitations)
    for qa in rca_result.evidence_quality_assessments:
        if qa.sampling_limitations:
            data_limitations.append(f"{qa.evidence_id}: {qa.sampling_limitations}")
    data_limitations = sorted(set(data_limitations))[:8]

    if rca_result.rca_status == "COMPLETED" and top_hyp is not None:
        exec_summary = (
            f"Root cause identified: {top_hyp.title} "
            f"(confidence: {rca_result.confidence_assessment.confidence_level}, "
            f"heuristic score: {top_hyp.support_score}/100). "
            f"{top_hyp.causal_explanation}"
        )
    elif rca_result.rca_status == "BUDGET_EXCEEDED":
        exec_summary = "RCA terminated due to execution budget limits; partial findings preserved."
    elif rca_result.rca_status == "CANCELLED":
        exec_summary = "RCA cancelled; partial findings preserved."
    else:
        exec_summary = (
            "RCA concluded as INCONCLUSIVE: available evidence does not sufficiently isolate "
            "a single definitive root cause."
        )

    evidence_refs = sorted(
        {
            lk.evidence_id
            for lk in supporting
            if not top_hyp or lk.hypothesis_id == top_hyp.hypothesis_id
        }
    )

    handoff = RemediationHandoff(
        investigation_id=investigation_id,
        incident_id=incident_id,
        selected_root_causes=[h.title for h in rca_result.selected_root_causes],
        affected_services=affected_services,
        contributing_factors=rca_result.contributing_factors,
        confidence_level=rca_result.confidence_assessment.confidence_level,
        evidence_refs=evidence_refs,
    )

    final_status: RCAStatus = rca_result.rca_status
    return RootCauseReport(
        report_id=f"rca_{uuid4().hex[:12]}",
        investigation_id=investigation_id,
        incident_id=incident_id,
        report_version=report_version,
        rca_status=final_status,
        executive_summary=exec_summary.strip(),
        incident_description=str(incident_context.get("description") or ""),
        affected_services=affected_services,
        observed_symptoms=observed_symptoms,
        incident_timeline=rca_result.incident_timeline,
        selected_root_causes=rca_result.selected_root_causes,
        contributing_factors=rca_result.contributing_factors,
        triggering_events=rca_result.triggering_events,
        causal_explanation=top_hyp.causal_explanation if top_hyp else "",
        causal_graph=rca_result.causal_graph,
        supporting_evidence=supporting,
        opposing_evidence=opposing,
        alternative_hypotheses=alternatives,
        hypothesis_ranking=rca_result.hypothesis_scores,
        confidence_assessment=rca_result.confidence_assessment,
        observed_impact=observed_symptoms[:2],
        unresolved_questions=[
            req.missing_evidence_description
            for req in rca_result.follow_up_requests
            if not req.resolved
        ],
        data_limitations=data_limitations,
        critic_review_status=critic_verdict,
        investigation_duration_seconds=round(duration_seconds, 2),
        tool_usage=tool_usage,
        token_usage=token_usage,
        estimated_cost_usd=round(estimated_cost_usd, 6),
        termination_reason=termination_reason,
        remediation_handoff=handoff,
        created_at=datetime.now(UTC),
    )
