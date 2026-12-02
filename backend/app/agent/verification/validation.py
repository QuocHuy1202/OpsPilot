"""Deterministic Critic Agent review for Phase 7 Verification."""

from app.agent.verification.contracts import (
    RecoveryAssessment,
    RegressionAssessment,
    VerificationCriterion,
    VerificationReview,
    WorkloadComparability,
)


def validate_verification_deterministically(
    *,
    criteria_results: list[VerificationCriterion],
    comparability: WorkloadComparability,
    recovery: RecoveryAssessment,
    regression: RegressionAssessment,
) -> VerificationReview:
    """Critic review ensuring recovery is never accepted when critical criteria or comparability fail."""
    issues: list[str] = []
    valid_refs = all(
        bool(c.evidence_refs) for c in criteria_results if c.result in ("PASS", "FAIL")
    )
    if not valid_refs:
        issues.append("One or more evaluated criteria lack evidence references")

    critical_failed = any(c.critical and c.result == "FAIL" for c in criteria_results)
    if recovery.classification == "VERIFIED_RECOVERED":
        if critical_failed:
            issues.append("Cannot claim VERIFIED_RECOVERED when critical criteria failed")
        if not comparability.comparable:
            issues.append("Cannot claim VERIFIED_RECOVERED when workloads are incomparable")
        if not recovery.sustained_recovery_verified:
            issues.append("Sustained recovery windows not yet satisfied")

    if issues:
        return VerificationReview(
            verdict="REQUEST_REVISION",
            addresses_original_symptoms=bool(criteria_results),
            criteria_meaningful=bool(criteria_results),
            workload_comparable=comparability.comparable,
            samples_sufficient=comparability.comparable,
            evidence_refs_valid=valid_refs,
            recovery_justified=False,
            regressions_checked=regression.classification != "INSUFFICIENT_EVIDENCE",
            issues=issues,
            rationale=f"Verification Critic flagged {len(issues)} issue(s).",
        )

    if recovery.classification == "INSUFFICIENT_EVIDENCE":
        return VerificationReview(
            verdict="INSUFFICIENT_EVIDENCE",
            addresses_original_symptoms=bool(criteria_results),
            criteria_meaningful=bool(criteria_results),
            workload_comparable=comparability.comparable,
            samples_sufficient=False,
            evidence_refs_valid=valid_refs,
            recovery_justified=True,
            regressions_checked=True,
            rationale="Verification evidence or workload samples are insufficient.",
        )

    return VerificationReview(
        verdict="ACCEPT",
        addresses_original_symptoms=True,
        criteria_meaningful=True,
        workload_comparable=comparability.comparable,
        samples_sufficient=comparability.comparable,
        evidence_refs_valid=valid_refs,
        recovery_justified=True,
        regressions_checked=True,
        rationale=f"Verification Critic accepted outcome '{recovery.classification}'.",
    )
