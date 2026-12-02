"""Deterministic Risk Assessment Engine for Phase 6 Remediation."""

from app.agent.remediation.contracts import (
    RemediationActionDefinition,
    RiskAssessment,
    RiskLevel,
)

_RISK_ORDER: dict[RiskLevel, int] = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def assess_action_risk(
    *,
    action: RemediationActionDefinition,
    proposed_risk: RiskLevel | None = None,
    confidence_level: str = "MEDIUM",
) -> RiskAssessment:
    """Enforce deterministic minimum risk level (LLM may never downgrade mandatory policy)."""
    min_risk = action.min_risk_level
    effective_risk = min_risk
    if proposed_risk and _RISK_ORDER[proposed_risk] > _RISK_ORDER[min_risk]:
        effective_risk = proposed_risk
    if confidence_level == "LOW" and _RISK_ORDER[effective_risk] < _RISK_ORDER["HIGH"]:
        effective_risk = "HIGH"

    blocked = effective_risk == "CRITICAL" or not action.enabled
    return RiskAssessment(
        risk_level=effective_risk,
        policy_min_risk_level=min_risk,
        data_modification_risk="Index metadata only"
        if action.side_effect_class == "schema_index"
        else "In-memory sandbox state",
        data_loss_risk="NONE",
        locking_behavior="Bounded lock_timeout=2000ms"
        if action.side_effect_class == "schema_index"
        else "Non-blocking",
        rollback_available=action.reversible,
        service_interruption="Minimal (<1s) in sandbox" if action.enabled else "Unavailable",
        blocked_by_policy=blocked,
        rationale=(
            action.availability_reason
            if not action.enabled
            else f"Policy-enforced risk={effective_risk} (min={min_risk}) for {action.action_id}."
        ),
    )
