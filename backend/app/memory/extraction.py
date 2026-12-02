"""Idempotent memory extraction pipeline from finalized incident outcomes."""

from typing import Any
from uuid import uuid4

from app.memory.contracts import MemoryProvenance, MemoryRecord, OutcomeLabel
from app.memory.policies import (
    compute_memory_content_hash,
    evaluate_memory_quality_gate,
    sanitize_memory_text,
)


def extract_memories_from_outcome(
    *,
    workspace_id: str,
    project_id: str,
    incident: dict[str, Any],
    investigation: dict[str, Any],
    rca_report: dict[str, Any],
    remediation_report: dict[str, Any] | None = None,
    verification_report: dict[str, Any] | None = None,
) -> list[MemoryRecord]:
    """Extract sanitized, provenance-bound Episodic, Semantic, and Procedural memories."""
    rca_status = str(rca_report.get("rca_status", "INCONCLUSIVE"))
    selected_causes = list(rca_report.get("selected_root_causes") or [])
    top_cause = selected_causes[0] if selected_causes else {}
    affected_services = list(rca_report.get("affected_services") or [])
    service_name = affected_services[0] if affected_services else "orders-api-sandbox"

    ev_refs = sorted(
        {
            str(e.get("evidence_id", ""))
            for e in (rca_report.get("supporting_evidence") or [])
            if e.get("evidence_id")
        }
    )

    rem_obj = remediation_report or {}
    exec_obj = rem_obj.get("execution") or {}
    elig_status = str((rem_obj.get("eligibility") or {}).get("status", ""))
    plan_obj = rem_obj.get("plan") or {}
    steps = plan_obj.get("steps") or []
    action_id = str(steps[0].get("action_id", "")) if steps else ""

    ver_obj = verification_report or {}
    recovery_obj = ver_obj.get("recovery") or {}
    recovery_cls = str(recovery_obj.get("classification", "INSUFFICIENT_EVIDENCE"))
    recovery_attr = str(
        recovery_obj.get(
            "recovery_attribution",
            "AGENT_REMEDIATED"
            if (recovery_cls == "VERIFIED_RECOVERED" and exec_obj.get("status") == "SUCCEEDED")
            else "RECOVERY_NOT_CONFIRMED",
        )
    )

    outcome_label: OutcomeLabel
    if (
        recovery_cls == "VERIFIED_RECOVERED"
        and exec_obj.get("status") == "SUCCEEDED"
        and recovery_attr in ("AGENT_REMEDIATED", "HUMAN_REMEDIATED")
    ):
        outcome_label = "VERIFIED_SUCCESS"
    elif exec_obj.get("status") in ("FAILED", "ROLLBACK_FAILED", "ROLLED_BACK") or recovery_cls in (
        "NOT_RECOVERED",
        "REGRESSION_DETECTED",
    ):
        outcome_label = "FAILED_EXPERIENCE"
    elif elig_status == "BLOCKED":
        outcome_label = "BLOCKED_EXPERIENCE"
    else:
        outcome_label = "INCONCLUSIVE_EXPERIENCE"

    prov = MemoryProvenance(
        workspace_id=workspace_id,
        project_id=project_id,
        service_name=service_name,
        source_incident_id=str(incident.get("id", "")),
        source_investigation_id=str(investigation.get("id", "")),
        source_rca_report_id=str(rca_report.get("report_id", "")),
        source_remediation_execution_id=str(exec_obj.get("execution_id", "")),
        source_verification_run_id=str(ver_obj.get("run_id", "")),
        evidence_refs=ev_refs,
    )

    title = sanitize_memory_text(str(incident.get("title") or "Incident Experience"), 200)
    symptoms = [
        sanitize_memory_text(str(s), 300) for s in (rca_report.get("observed_symptoms") or [])[:4]
    ]
    rc_summary = sanitize_memory_text(str(top_cause.get("title") or "Inconclusive"), 400)
    exec_summary = sanitize_memory_text(str(rca_report.get("executive_summary") or title), 800)

    records: list[MemoryRecord] = []

    # 1. Episodic Memory (always extracted for terminal outcomes)
    ep_gate = evaluate_memory_quality_gate(
        memory_type="EPISODIC",
        rca_status=rca_status,
        recovery_classification=recovery_cls,
        evidence_refs=ev_refs,
        outcome_label=outcome_label,
        recovery_attribution=recovery_attr,
    )
    ep_payload = {
        "type": "EPISODIC",
        "rca_report_id": prov.source_rca_report_id,
        "verification_run_id": prov.source_verification_run_id,
        "outcome_label": outcome_label,
    }
    records.append(
        MemoryRecord(
            memory_id=f"mem_{uuid4().hex[:12]}",
            workspace_id=workspace_id,
            service_name=service_name,
            memory_type="EPISODIC",
            title=f"[{outcome_label}] {title}",
            summary=exec_summary,
            symptoms=symptoms,
            root_cause_summary=rc_summary,
            remediation_action_id=action_id,
            outcome_label=outcome_label,
            status=ep_gate.assigned_status,
            content_hash=compute_memory_content_hash(ep_payload),
            provenance=prov,
            content_json={
                "incident_title": title,
                "rca_status": rca_status,
                "recovery_classification": recovery_cls,
                "action_id": action_id,
                "quality_reasons": ep_gate.reasons,
            },
        )
    )

    # 2. Semantic Memory (only promoted when RCA completed, evidence valid, and recovery verified)
    sem_gate = evaluate_memory_quality_gate(
        memory_type="SEMANTIC",
        rca_status=rca_status,
        recovery_classification=recovery_cls,
        evidence_refs=ev_refs,
        outcome_label=outcome_label,
        recovery_attribution=recovery_attr,
    )
    if sem_gate.passed and top_cause:
        sem_payload = {
            "type": "SEMANTIC",
            "service": service_name,
            "root_cause": rc_summary,
            "action_id": action_id,
        }
        records.append(
            MemoryRecord(
                memory_id=f"mem_{uuid4().hex[:12]}",
                workspace_id=workspace_id,
                service_name=service_name,
                memory_type="SEMANTIC",
                title=f"Pattern: {rc_summary}",
                summary=sanitize_memory_text(
                    f"In {service_name}, symptoms ({'; '.join(symptoms[:2])}) correlated with {rc_summary}.",
                    800,
                ),
                symptoms=symptoms,
                root_cause_summary=rc_summary,
                remediation_action_id=action_id,
                outcome_label=outcome_label,
                status=sem_gate.assigned_status,
                content_hash=compute_memory_content_hash(sem_payload),
                provenance=prov,
                content_json={
                    "knowledge_statement": f"{rc_summary} on {service_name}",
                    "limitations": ["Derived from sandbox observation; verify current telemetry."],
                },
            )
        )

    # 3. Procedural Runbook (advisory only, REVIEW_REQUIRED until operator review)
    proc_gate = evaluate_memory_quality_gate(
        memory_type="PROCEDURAL",
        rca_status=rca_status,
        recovery_classification=recovery_cls,
        evidence_refs=ev_refs,
        outcome_label=outcome_label,
        recovery_attribution=recovery_attr,
    )
    if proc_gate.passed and action_id:
        proc_payload = {
            "type": "PROCEDURAL",
            "service": service_name,
            "action_id": action_id,
            "root_cause": rc_summary,
        }
        records.append(
            MemoryRecord(
                memory_id=f"mem_{uuid4().hex[:12]}",
                workspace_id=workspace_id,
                service_name=service_name,
                memory_type="PROCEDURAL",
                title=f"Runbook: {action_id} for {service_name}",
                summary=sanitize_memory_text(
                    f"Advisory runbook for {rc_summary}. Suggested registered action: {action_id} (requires approval).",
                    800,
                ),
                symptoms=symptoms,
                root_cause_summary=rc_summary,
                remediation_action_id=action_id,
                outcome_label=outcome_label,
                status=proc_gate.assigned_status,
                content_hash=compute_memory_content_hash(proc_payload),
                provenance=prov,
                content_json={
                    "advisory_only": True,
                    "suggested_action_id": action_id,
                    "requires_human_approval": True,
                },
            )
        )

    return records
