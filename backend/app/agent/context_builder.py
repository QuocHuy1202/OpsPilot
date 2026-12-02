"""Bounded context builder isolating specialists from unrestricted history."""

from typing import Any

from app.agent.state import InvestigationState


def build_supervisor_context(state: InvestigationState) -> dict[str, Any]:
    """Build bounded planning context for the Supervisor Agent."""
    evidence_summaries = [
        {
            "evidence_id": ev.get("evidence_id"),
            "source_service": ev.get("source_service"),
            "completeness": ev.get("completeness"),
            "observation": ev.get("observation"),
        }
        for ev in (state.get("evidence_records") or [])[-20:]
    ]
    findings_summaries = [
        {
            "agent_id": f.get("agent_id"),
            "status": f.get("status"),
            "observed_facts": (f.get("observed_facts") or [])[:5],
            "candidate_explanations": (f.get("candidate_explanations") or [])[:3],
            "missing_information": (f.get("missing_information") or [])[:3],
        }
        for f in (state.get("agent_findings") or [])[-12:]
    ]
    return {
        "objective": state.get("investigation_objective", ""),
        "incident_context": state.get("incident_context", {}),
        "iteration_count": state.get("iteration_count", 0),
        "plan_version": state.get("plan_version", 0),
        "completed_task_count": len(state.get("completed_tasks") or []),
        "failed_task_count": len(state.get("failed_tasks") or []),
        "evidence_summaries": evidence_summaries,
        "findings_summaries": findings_summaries,
        "critic_findings": state.get("critic_findings") or {},
        "rca_status": state.get("rca_status", "NOT_STARTED"),
        "rca_iteration_count": state.get("rca_iteration_count", 0),
        "rca_review_result": state.get("rca_review_result") or {},
        "rca_follow_up_requests": state.get("rca_follow_up_requests") or [],
        "historical_memories": (state.get("historical_memories") or [])[:5],
        "remaining_budget": state.get("remaining_budget") or {},
    }


def build_specialist_context(
    state: InvestigationState,
    *,
    task: dict[str, Any],
) -> dict[str, Any]:
    """Build task-scoped bounded context for a single specialist worker."""
    recent_ev = [
        {
            "evidence_id": ev.get("evidence_id"),
            "source_type": ev.get("source_type"),
            "source_service": ev.get("source_service"),
            "observation": ev.get("observation"),
        }
        for ev in (state.get("evidence_records") or [])[-10:]
    ]
    return {
        "task_id": task.get("task_id"),
        "task_objective": task.get("objective", ""),
        "incident_context": state.get("incident_context", {}),
        "observation_time_range": state.get("observation_time_range", {}),
        "existing_evidence_refs": [e["evidence_id"] for e in recent_ev if e.get("evidence_id")],
        "recent_evidence_summaries": recent_ev,
        "unresolved_questions": (state.get("unresolved_questions") or [])[:5],
    }
