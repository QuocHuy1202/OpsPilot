"""Observable-only InvestigationComplexityAssessment (never reads evaluator labels)."""

from app.agent.optimization.contracts import (
    ComplexityLevel,
    InvestigationComplexityAssessment,
)


def assess_investigation_complexity(
    *,
    symptoms_text: str,
    severity: str = "medium",
    affected_services_count: int = 1,
    contradictions_count: int = 0,
    recent_deployments_count: int = 0,
    evidence_count: int = 0,
) -> InvestigationComplexityAssessment:
    """Classify complexity from observable incident signals and current evidence."""
    clauses = [c.strip() for c in symptoms_text.replace(";", ".").split(".") if c.strip()]
    symptom_count = max(1, len(clauses))

    score = 0
    if severity.lower() == "critical":
        score += 3
    elif severity.lower() == "high":
        score += 2
    elif severity.lower() == "medium":
        score += 1

    if affected_services_count >= 3:
        score += 3
    elif affected_services_count == 2:
        score += 2

    if contradictions_count > 0:
        score += 2
    if recent_deployments_count > 0:
        score += 1
    if symptom_count >= 3:
        score += 1

    level: ComplexityLevel
    if not symptoms_text.strip():
        level = "UNKNOWN"
        spec_budget, tool_budget = 2, 8
    elif severity.lower() == "critical" and (
        affected_services_count >= 2 or contradictions_count > 0
    ):
        level = "CRITICAL"
        spec_budget, tool_budget = 5, 25
    elif score >= 5:
        level = "COMPLEX"
        spec_budget, tool_budget = 4, 18
    elif score >= 3:
        level = "MODERATE"
        spec_budget, tool_budget = 3, 12
    else:
        level = "SIMPLE"
        spec_budget, tool_budget = 3, 10

    return InvestigationComplexityAssessment(
        level=level,
        affected_services_count=affected_services_count,
        symptom_count=symptom_count,
        severity=severity,
        contradictions_count=contradictions_count,
        recent_deployments_count=recent_deployments_count,
        recommended_specialist_budget=spec_budget,
        recommended_tool_budget=tool_budget,
        rationale=(
            f"severity={severity}, services={affected_services_count}, "
            f"symptoms={symptom_count}, contradictions={contradictions_count}, evidence={evidence_count}"
        ),
    )
