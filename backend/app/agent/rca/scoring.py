"""Configurable heuristic hypothesis scoring and rule-based confidence assessment.

IMPORTANT: Initial weights are engineering heuristics for relative hypothesis ranking,
not statistically calibrated probabilities. They will be benchmarked in Phase 9.
"""

from pydantic import BaseModel, Field

from app.agent.rca.contracts import (
    ConfidenceAssessment,
    ConfidenceLevel,
    Contradiction,
    EvidenceQualityAssessment,
    Hypothesis,
    HypothesisEvidence,
    HypothesisScore,
)


class ScoringWeights(BaseModel):
    """Configurable, versioned heuristic scoring weights."""

    weights_version: str = "rca-heuristic-v1"
    support_weight: float = Field(default=35.0, ge=0.0)
    corroboration_weight: float = Field(default=25.0, ge=0.0)
    quality_weight: float = Field(default=15.0, ge=0.0)
    temporal_weight: float = Field(default=15.0, ge=0.0)
    causal_plausibility_weight: float = Field(default=10.0, ge=0.0)
    opposing_penalty_weight: float = Field(default=30.0, ge=0.0)
    missing_critical_penalty_weight: float = Field(default=15.0, ge=0.0)


def score_hypothesis(
    *,
    hypothesis: Hypothesis,
    evidence_links: list[HypothesisEvidence],
    quality_map: dict[str, EvidenceQualityAssessment],
    temporal_consistency: float = 0.8,
    causal_plausibility: float = 0.8,
    weights: ScoringWeights | None = None,
) -> HypothesisScore:
    """Compute a bounded, reproducible heuristic score without double-counting correlated sources."""
    w = weights or ScoringWeights()
    h_links = [lk for lk in evidence_links if lk.hypothesis_id == hypothesis.hypothesis_id]
    supporting = [lk for lk in h_links if lk.relationship == "SUPPORTS"]
    opposing = [lk for lk in h_links if lk.relationship == "CONTRADICTS"]

    # Deduplicate supporting evidence by independence_group so correlated telemetry isn't double-counted
    best_by_group: dict[str, float] = {}
    for lk in supporting:
        qa = quality_map.get(lk.evidence_id)
        grp = qa.independence_group if qa else lk.evidence_id
        q_score = qa.overall_quality_score if qa else lk.quality_score
        weighted = lk.relevance_score * q_score
        if grp not in best_by_group or weighted > best_by_group[grp]:
            best_by_group[grp] = weighted

    indep_count = len(best_by_group)
    avg_support = (sum(best_by_group.values()) / indep_count) if indep_count else 0.0
    corroboration_factor = min(1.0, indep_count / 3.0)

    all_quals = [
        quality_map[lk.evidence_id].overall_quality_score
        for lk in supporting
        if lk.evidence_id in quality_map
    ]
    avg_quality = (sum(all_quals) / len(all_quals)) if all_quals else 0.0

    expected_count = max(1, len(hypothesis.expected_symptoms) + len(hypothesis.missing_evidence))
    coverage = min(1.0, len(supporting) / expected_count)

    opposing_groups: dict[str, float] = {}
    for lk in opposing:
        qa = quality_map.get(lk.evidence_id)
        grp = qa.independence_group if qa else lk.evidence_id
        q_score = qa.overall_quality_score if qa else lk.quality_score
        val = lk.relevance_score * q_score
        if grp not in opposing_groups or val > opposing_groups[grp]:
            opposing_groups[grp] = val

    avg_opposing = sum(opposing_groups.values()) / len(opposing_groups) if opposing_groups else 0.0

    missing_ratio = min(1.0, len(hypothesis.missing_evidence) / 3.0)

    supporting_pts = w.support_weight * avg_support
    corroboration_pts = w.corroboration_weight * corroboration_factor
    quality_pts = w.quality_weight * avg_quality
    temporal_pts = w.temporal_weight * max(0.0, min(1.0, temporal_consistency))
    causal_pts = w.causal_plausibility_weight * max(0.0, min(1.0, causal_plausibility))
    opposing_pen = w.opposing_penalty_weight * avg_opposing
    missing_pen = w.missing_critical_penalty_weight * missing_ratio

    raw = (
        supporting_pts
        + corroboration_pts
        + quality_pts
        + temporal_pts
        + causal_pts
        - opposing_pen
        - missing_pen
    )
    if not supporting:
        # Never reward unsupported hypotheses
        raw = min(raw, 20.0)
    total = round(max(0.0, min(100.0, raw)), 2)

    explanation = (
        f"Heuristic score {total}/100 ({indep_count} independent supporting source group(s), "
        f"{len(opposing_groups)} opposing group(s), missing={len(hypothesis.missing_evidence)})."
    )

    return HypothesisScore(
        hypothesis_id=hypothesis.hypothesis_id,
        weights_version=w.weights_version,
        total_score=total,
        supporting_strength=round(supporting_pts, 2),
        opposing_penalty=round(opposing_pen, 2),
        evidence_quality_factor=round(avg_quality, 3),
        evidence_coverage_factor=round(coverage, 3),
        independent_corroboration_count=indep_count,
        temporal_consistency_factor=round(temporal_consistency, 3),
        causal_plausibility_factor=round(causal_plausibility, 3),
        missing_critical_penalty=round(missing_pen, 2),
        explanation=explanation,
    )


def assess_confidence(
    *,
    top_hypothesis: Hypothesis | None,
    top_score: HypothesisScore | None,
    competing_hypotheses: list[Hypothesis],
    contradictions: list[Contradiction],
    evidence_count: int,
) -> ConfidenceAssessment:
    """Assess qualitative confidence strictly from evidence conditions (not score alone)."""
    limitations: list[str] = []
    if evidence_count == 0 or top_hypothesis is None or top_score is None:
        return ConfidenceAssessment(
            confidence_level="INSUFFICIENT_EVIDENCE",
            limitations=["No validated evidence or hypotheses available."],
            rationale="Cannot establish root cause without collected telemetry evidence.",
        )

    strong_evidence = (
        top_score.supporting_strength >= 22.0 and top_score.evidence_quality_factor >= 0.70
    )
    indep = top_score.independent_corroboration_count
    coherent_causal = bool(top_hypothesis.causal_explanation.strip())
    unresolved_critical = sum(
        1 for c in contradictions if not c.resolved and c.severity == "CRITICAL"
    )
    alternatives_covered = len(competing_hypotheses) >= 2 or bool(
        top_hypothesis.alternative_explanations
    )

    if not strong_evidence:
        limitations.append(
            "Supporting evidence strength or quality is below high-confidence threshold."
        )
    if indep < 2:
        limitations.append("Fewer than two independent corroborating telemetry sources.")
    if not coherent_causal:
        limitations.append("Causal explanation is incomplete.")
    if unresolved_critical > 0:
        limitations.append(f"{unresolved_critical} unresolved critical contradiction(s) remain.")
    if not alternatives_covered:
        limitations.append("Competing alternative explanations were not sufficiently evaluated.")
    if top_hypothesis.missing_evidence:
        limitations.append(
            f"Missing evidence remains: {', '.join(top_hypothesis.missing_evidence[:3])}."
        )

    level: ConfidenceLevel
    if (
        strong_evidence
        and indep >= 2
        and coherent_causal
        and unresolved_critical == 0
        and alternatives_covered
        and not top_hypothesis.missing_evidence
    ):
        level = "HIGH"
        rationale = "Strong independent corroboration, coherent causal chain, and no critical contradictions."
    elif top_score.independent_corroboration_count >= 1 and top_score.supporting_strength >= 15.0:
        level = "MEDIUM"
        rationale = (
            "Supported by direct evidence, but one or more high-confidence criteria remain open."
        )
    elif top_score.supporting_strength > 0:
        level = "LOW"
        rationale = "Weak or incomplete supporting evidence; treat conclusion as tentative."
    else:
        level = "INSUFFICIENT_EVIDENCE"
        rationale = "Collected evidence does not substantiate any proposed root cause."

    return ConfidenceAssessment(
        confidence_level=level,
        strong_relevant_evidence=strong_evidence,
        independent_corroboration_count=indep,
        coherent_causal_explanation=coherent_causal,
        unresolved_critical_contradictions=unresolved_critical,
        alternative_explanations_covered=alternatives_covered,
        limitations=limitations,
        rationale=rationale,
    )
