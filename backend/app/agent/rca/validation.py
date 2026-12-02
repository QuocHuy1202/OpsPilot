"""Deterministic structural validation for RCA results and Critic RCA review."""

from typing import Any

from app.agent.rca.contracts import (
    FollowUpInvestigationRequest,
    RCACriticVerdict,
    RCAReviewResult,
    RootCauseAnalysisResult,
)


def validate_rca_deterministically(
    *,
    rca_result: RootCauseAnalysisResult,
    evidence_records: list[dict[str, Any]],
) -> RCAReviewResult:
    """Perform deterministic structural checks on an RCA result before Critic LLM review."""
    valid_ids = {str(ev.get("evidence_id")) for ev in evidence_records if ev.get("evidence_id")}
    unsupported: list[str] = []
    contradictions = [c.description for c in rca_result.unresolved_contradictions if not c.resolved]
    missing: list[str] = []

    if not evidence_records or not rca_result.hypotheses:
        has_fu = bool(rca_result.follow_up_requests)
        return RCAReviewResult(
            verdict="REQUEST_MORE_EVIDENCE" if has_fu else "INSUFFICIENT_EVIDENCE",
            explains_symptoms=False,
            evidence_refs_valid=bool(evidence_records),
            causal_explanation_supported=False,
            competing_hypotheses_considered=len(rca_result.hypotheses) >= 2,
            contradictions_addressed=not contradictions,
            temporal_consistency_ok=True,
            confidence_justified=rca_result.confidence_assessment.confidence_level
            in ("LOW", "INSUFFICIENT_EVIDENCE"),
            missing_evidence=[r.missing_evidence_description for r in rca_result.follow_up_requests]
            or ["Collect telemetry evidence and generate hypotheses"],
            follow_up_requests=list(rca_result.follow_up_requests),
            rationale=(
                "Targeted follow-up investigation requested to collect missing telemetry."
                if has_fu
                else "Insufficient evidence or no hypotheses generated for root cause analysis."
            ),
        )

    # 1. Verify all hypothesis & causal graph evidence references exist
    for h in rca_result.hypotheses:
        for ref in h.supporting_evidence_ids + h.opposing_evidence_ids:
            if ref not in valid_ids:
                unsupported.append(
                    f"Hypothesis '{h.hypothesis_id}' references unknown evidence '{ref}'"
                )
        missing.extend(h.missing_evidence)

    for link in rca_result.hypothesis_evidence:
        if link.evidence_id not in valid_ids:
            unsupported.append(f"Evidence link references unknown evidence '{link.evidence_id}'")

    if rca_result.causal_graph.validation_errors:
        unsupported.extend(rca_result.causal_graph.validation_errors)

    top_hyp = rca_result.selected_root_causes[0] if rca_result.selected_root_causes else None
    explains_symptoms = bool(top_hyp and top_hyp.supporting_evidence_ids)
    causal_supported = bool(top_hyp and top_hyp.causal_explanation.strip()) and not bool(
        rca_result.causal_graph.validation_errors
    )
    competing_considered = len(rca_result.hypotheses) >= 2 or bool(
        top_hyp and top_hyp.alternative_explanations
    )

    # Check if confidence is over-claimed relative to evidence
    conf = rca_result.confidence_assessment
    exceeds_evidence = False
    if conf.confidence_level == "HIGH" and (
        conf.independent_corroboration_count < 2
        or conf.unresolved_critical_contradictions > 0
        or bool(unsupported)
    ):
        exceeds_evidence = True
        unsupported.append(
            "HIGH confidence claimed without meeting corroboration/contradiction rules"
        )

    # Check if top hypothesis confuses a mere symptom/factor with a root cause
    confuses_factor = False
    if top_hyp and top_hyp.category == "symptom":
        confuses_factor = True
        unsupported.append(
            "Selected root cause is categorized as a symptom rather than a root cause"
        )

    follow_ups: list[FollowUpInvestigationRequest] = list(rca_result.follow_up_requests)

    verdict: RCACriticVerdict
    if unsupported or confuses_factor or exceeds_evidence:
        verdict = "REQUEST_REVISION"
        rationale = (
            f"Structural validation found {len(unsupported)} issue(s) requiring RCA revision."
        )
    elif follow_ups and conf.confidence_level in ("LOW", "INSUFFICIENT_EVIDENCE"):
        verdict = "REQUEST_MORE_EVIDENCE"
        rationale = "Targeted follow-up investigation requested to resolve missing evidence."
    elif rca_result.rca_status == "INCONCLUSIVE" or (
        conf.confidence_level == "INSUFFICIENT_EVIDENCE"
    ):
        verdict = "INSUFFICIENT_EVIDENCE"
        rationale = "Evidence is insufficient to definitively distinguish competing hypotheses."
    else:
        verdict = "ACCEPT"
        rationale = (
            f"RCA validated with {len(rca_result.hypotheses)} hypothesis(es), "
            f"confidence={conf.confidence_level}."
        )

    return RCAReviewResult(
        verdict=verdict,
        explains_symptoms=explains_symptoms,
        evidence_refs_valid=not any("unknown evidence" in u for u in unsupported),
        causal_explanation_supported=causal_supported,
        competing_hypotheses_considered=competing_considered,
        contradictions_addressed=not contradictions,
        temporal_consistency_ok=True,
        confidence_justified=not exceeds_evidence,
        exceeds_evidence=exceeds_evidence,
        confuses_factor_with_root_cause=confuses_factor,
        unsupported_claims=unsupported,
        contradictions=contradictions,
        missing_evidence=sorted(set(missing))[:5],
        follow_up_requests=follow_ups,
        rationale=rationale,
    )
