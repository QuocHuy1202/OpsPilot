"""Deterministic RCA Eligibility Gate for Phase 6 Remediation."""

from typing import Any

from app.agent.remediation.contracts import RemediationEligibilityResult


def evaluate_rca_eligibility(
    *,
    rca_report: dict[str, Any],
    rca_review: dict[str, Any] | None = None,
) -> RemediationEligibilityResult:
    """Deterministically evaluate whether an immutable RCA report is eligible for remediation.

    An inconclusive RCA, unresolved critical contradiction, or insufficient confidence
    must never authorize executable remediation.
    """
    report_id = str(rca_report.get("report_id", ""))
    report_version = int(rca_report.get("report_version") or 1)
    rca_status = str(rca_report.get("rca_status", "INCONCLUSIVE"))
    conf_obj = rca_report.get("confidence_assessment") or {}
    conf_level = str(conf_obj.get("confidence_level", "INSUFFICIENT_EVIDENCE"))
    unresolved_critical = int(conf_obj.get("unresolved_critical_contradictions") or 0)
    selected = list(rca_report.get("selected_root_causes") or [])
    supporting = list(rca_report.get("supporting_evidence") or [])
    critic_status = str(
        (rca_review or {}).get("verdict")
        or rca_report.get("critic_review_status", "INSUFFICIENT_EVIDENCE")
    )

    blocking: list[str] = []
    missing = list(rca_report.get("unresolved_questions") or [])

    if not report_id or rca_status != "COMPLETED":
        blocking.append(f"RCA status is '{rca_status}' (must be COMPLETED)")
    if not selected:
        blocking.append("No selected root cause in RCA report")
    if not supporting:
        blocking.append("No supporting evidence mapped to selected root cause")
    if critic_status != "ACCEPT":
        blocking.append(f"Critic RCA review status is '{critic_status}' (must be ACCEPT)")
    if unresolved_critical > 0:
        blocking.append(f"{unresolved_critical} unresolved critical contradiction(s) in RCA")
    if conf_level == "INSUFFICIENT_EVIDENCE":
        blocking.append("RCA confidence level is INSUFFICIENT_EVIDENCE")

    if blocking:
        status = (
            "REQUIRES_MORE_EVIDENCE"
            if missing and conf_level == "INSUFFICIENT_EVIDENCE"
            else "BLOCKED"
        )
        return RemediationEligibilityResult(
            status=status,
            rca_report_id=report_id,
            rca_report_version=report_version,
            blocking_reasons=blocking,
            missing_evidence=missing[:5],
            compatible_action_ids=[],
        )

    if conf_level == "LOW":
        return RemediationEligibilityResult(
            status="RECOMMENDATION_ONLY",
            rca_report_id=report_id,
            rca_report_version=report_version,
            blocking_reasons=["LOW confidence RCA is restricted to non-executable recommendations"],
            missing_evidence=missing[:5],
            compatible_action_ids=[],
        )

    # Determine compatible allowlisted actions from RCA evidence/resource/category (no scenario IDs!)
    top = selected[0]
    text = (
        f"{top.get('title', '')} {top.get('proposed_cause', '')} "
        f"{top.get('affected_resource', '')} {top.get('affected_service', '')}"
    ).lower()
    compatible: list[str] = []
    if "index" in text or "seq scan" in text or "sequential scan" in text:
        compatible.append("restore_approved_index")
    if "pool" in text or "503" in text or "exhaust" in text:
        compatible.append("recover_sandbox_connection_pool")
    if "inventory" in text or "downstream" in text or "502" in text:
        compatible.append("restore_sandbox_dependency")
    if "keyerror" in text or "regression" in text or "cpu" in text or "statistics" in text:
        compatible.append("restore_approved_application_implementation")

    if not compatible:
        return RemediationEligibilityResult(
            status="RECOMMENDATION_ONLY",
            rca_report_id=report_id,
            rca_report_version=report_version,
            blocking_reasons=["No compatible allowlisted sandbox remediation action matches RCA"],
            compatible_action_ids=[],
        )

    return RemediationEligibilityResult(
        status="ELIGIBLE",
        rca_report_id=report_id,
        rca_report_version=report_version,
        blocking_reasons=[],
        missing_evidence=missing[:5],
        compatible_action_ids=compatible,
    )
