"""Evidence sufficiency and safe early-stopping assessment."""

from app.agent.optimization.contracts import (
    EvidenceSufficiencyAssessment,
    OptimizationPolicy,
    SufficiencyOutcome,
)


def assess_evidence_sufficiency(
    *,
    evidence_count: int,
    independent_groups_count: int,
    contradictions_count: int,
    remaining_budget_ratio: float,
    policy: OptimizationPolicy,
) -> EvidenceSufficiencyAssessment:
    """Determine if evidence is sufficient to stop collecting (never bypasses RCA/Critic)."""
    if remaining_budget_ratio <= 0.0:
        outcome: SufficiencyOutcome = "BUDGET_EXHAUSTED"
        stop = True
        reason = "Investigation budget exhausted; proceed to synthesis with available evidence."
    elif contradictions_count > 0:
        outcome = "CONTRADICTORY"
        stop = False
        reason = "Contradictory observations present; do not early-stop until resolved."
    elif evidence_count == 0:
        outcome = "NEEDS_MORE_EVIDENCE"
        stop = False
        reason = "No verified evidence collected yet."
    elif policy.early_stopping_enabled and independent_groups_count >= 3 and evidence_count >= 3:
        outcome = "SUFFICIENT"
        stop = True
        reason = "Multiple independent evidence groups collected without contradictions."
    else:
        outcome = "NEEDS_MORE_EVIDENCE"
        stop = False
        reason = "Additional independent observations recommended."

    return EvidenceSufficiencyAssessment(
        outcome=outcome,
        evidence_count=evidence_count,
        independent_groups_count=independent_groups_count,
        contradictions_count=contradictions_count,
        remaining_budget_ratio=round(remaining_budget_ratio, 4),
        should_stop_collecting=stop,
        reason=reason,
    )
