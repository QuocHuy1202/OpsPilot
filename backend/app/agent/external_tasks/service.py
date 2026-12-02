"""Durable external task lifecycle: atomic claims, leases, evidence verification, and submission."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.agent.registry import get_agent_registry
from app.agent.runtime.contracts import AgentTaskResult
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.redaction import redact_text
from app.db.models import (
    Incident,
    Investigation,
    InvestigationEvent,
    InvestigationTaskRecord,
    ToolCall,
)
from app.services.observability_service import record_audit_log


async def _next_event_seq(session: AsyncSession, investigation_id: UUID) -> int:
    last = (
        await session.execute(
            select(InvestigationEvent.sequence)
            .where(InvestigationEvent.investigation_id == investigation_id)
            .order_by(desc(InvestigationEvent.sequence))
            .limit(1)
        )
    ).scalar_one_or_none()
    return int(last or 0) + 1


async def list_pending_external_tasks(
    session: AsyncSession,
    workspace_id: UUID,
    investigation_id: UUID | None = None,
) -> list[dict[str, Any]]:
    """List pending or lease-expired external agent tasks scoped to workspace."""
    stmt = select(InvestigationTaskRecord).where(
        InvestigationTaskRecord.workspace_id == workspace_id,
        InvestigationTaskRecord.status.in_(["PENDING", "WAITING_FOR_USER", "WAITING_FOR_RUNTIME"]),
    )
    if investigation_id is not None:
        stmt = stmt.where(InvestigationTaskRecord.investigation_id == investigation_id)
    tasks = list(
        (await session.execute(stmt.order_by(InvestigationTaskRecord.created_at.asc()))).scalars()
    )
    return [
        {
            "id": str(t.id),
            "task_id": t.task_id,
            "investigation_id": str(t.investigation_id),
            "assigned_agent_id": t.assigned_agent_id,
            "objective": redact_text(t.objective),
            "status": t.status,
            "created_at": t.created_at.isoformat(),
        }
        for t in tasks
    ]


async def claim_external_task(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    task_id: str,
    holder_id: str,
    actor_id: UUID,
    lease_seconds: int = 180,
) -> dict[str, Any]:
    """Atomically claim a pending or expired external task with a bounded lease."""
    task = (
        await session.execute(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.workspace_id == workspace_id,
                InvestigationTaskRecord.task_id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task is None:
        raise NotFoundError(f"Task '{task_id}' not found in workspace")

    now = datetime.now(UTC)
    findings = dict(task.findings_json or {})
    lease = dict(findings.get("external_lease") or {})

    if task.status in ("COMPLETED", "CANCELLED"):
        raise ConflictError(f"Task '{task_id}' is already terminal ({task.status})")

    if task.status in ("CLAIMED", "RUNNING"):
        exp_raw = lease.get("expires_at")
        if exp_raw:
            exp_dt = datetime.fromisoformat(str(exp_raw))
            if exp_dt > now and lease.get("holder_id") != holder_id:
                raise ConflictError(f"Task '{task_id}' is currently leased by another holder")

    expires_at = now + timedelta(seconds=lease_seconds)
    version = int(lease.get("task_version", 0)) + 1
    lease_id = f"lease_{uuid4().hex[:12]}"
    findings["external_lease"] = {
        "lease_id": lease_id,
        "holder_id": holder_id,
        "task_version": version,
        "claimed_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }
    task.findings_json = findings
    task.status = "CLAIMED"
    flag_modified(task, "findings_json")

    seq = await _next_event_seq(session, task.investigation_id)
    session.add(
        InvestigationEvent(
            investigation_id=task.investigation_id,
            workspace_id=workspace_id,
            sequence=seq,
            event_type="external_task.claimed",
            payload={"task_id": task_id, "holder_id": holder_id, "task_version": version},
        )
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_task.claimed",
        target_type="investigation_task",
        target_id=task_id,
        metadata={"holder_id": holder_id, "lease_id": lease_id},
    )
    await session.commit()
    return {
        "task_id": task.task_id,
        "lease_id": lease_id,
        "task_version": version,
        "expires_at": expires_at.isoformat(),
        "status": task.status,
    }


async def get_external_task_context(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    task_id: str,
) -> dict[str, Any]:
    """Return bounded, symptom-only task context for an external Agent (never ground truth)."""
    task = (
        await session.execute(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.workspace_id == workspace_id,
                InvestigationTaskRecord.task_id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task is None:
        raise NotFoundError(f"Task '{task_id}' not found")

    inv = (
        await session.execute(
            select(Investigation).where(Investigation.id == task.investigation_id)
        )
    ).scalar_one()
    inc = (
        await session.execute(select(Incident).where(Incident.id == inv.incident_id))
    ).scalar_one()

    agent_def = get_agent_registry().resolve(task.assigned_agent_id)
    lease = (task.findings_json or {}).get("external_lease") or {}
    return {
        "workspace_id": str(workspace_id),
        "investigation_id": str(inv.id),
        "task_id": task.task_id,
        "task_version": int(lease.get("task_version", 1)),
        "agent_role": task.assigned_agent_id,
        "role_description": agent_def.description,
        "responsibilities": list(agent_def.responsibilities),
        "allowed_tools": list(agent_def.allowed_tools),
        "objective": redact_text(task.objective),
        "incident_symptoms": redact_text(f"{inc.title}: {inc.description}"),
        "relevant_evidence_refs": list(task.evidence_refs or []),
    }


async def submit_external_task_result(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    task_id: str,
    holder_id: str,
    actor_id: UUID,
    result: AgentTaskResult,
) -> dict[str, Any]:
    """Validate untrusted external AgentTaskResult, check evidence provenance, and persist."""
    task = (
        await session.execute(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.workspace_id == workspace_id,
                InvestigationTaskRecord.task_id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task is None:
        raise NotFoundError(f"Task '{task_id}' not found")

    findings = dict(task.findings_json or {})
    lease = dict(findings.get("external_lease") or {})
    if lease.get("holder_id") != holder_id:
        raise ForbiddenError("Task result rejected: caller does not hold active lease")
    if int(lease.get("task_version", 1)) != result.task_version:
        raise ConflictError("Stale task_version submitted; claim again if lease expired")

    # Verify every submitted evidence_ref exists in persisted ToolCall records for this workspace
    if result.evidence_refs:
        tool_calls = (
            await session.execute(
                select(ToolCall.evidence_refs).where(ToolCall.workspace_id == workspace_id)
            )
        ).scalars()
        known_refs = {ref for refs in tool_calls for ref in (refs or [])}
        known_refs.update(task.evidence_refs or [])
        fabricated = [r for r in result.evidence_refs if r not in known_refs]
        if fabricated:
            raise ForbiddenError(f"Rejected fabricated or unverified evidence_refs: {fabricated}")

    findings["summary"] = redact_text(result.summary)
    findings["observed_facts"] = [redact_text(f) for f in result.observed_facts]
    findings["candidate_explanations"] = [redact_text(c) for c in result.candidate_explanations]
    findings["additional_evidence_requests"] = [
        redact_text(q) for q in result.additional_evidence_requests
    ]
    findings["external_usage"] = result.usage.model_dump(mode="json")

    task.findings_json = findings
    task.evidence_refs = list(dict.fromkeys([*(task.evidence_refs or []), *result.evidence_refs]))
    task.status = "COMPLETED" if result.status == "COMPLETED" else "FAILED"
    flag_modified(task, "findings_json")

    seq = await _next_event_seq(session, task.investigation_id)
    session.add(
        InvestigationEvent(
            investigation_id=task.investigation_id,
            workspace_id=workspace_id,
            sequence=seq,
            event_type="external_task.submitted",
            payload={
                "task_id": task_id,
                "status": task.status,
                "evidence_count": len(task.evidence_refs),
            },
        )
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_task.submitted",
        target_type="investigation_task",
        target_id=task_id,
        metadata={"status": task.status, "evidence_count": len(task.evidence_refs)},
    )
    await session.commit()

    # Check if all external tasks for this investigation have finished
    remaining = (
        await session.execute(
            select(InvestigationTaskRecord.id).where(
                InvestigationTaskRecord.investigation_id == task.investigation_id,
                InvestigationTaskRecord.status.in_(
                    ["PENDING", "CLAIMED", "RUNNING", "WAITING_FOR_USER", "WAITING_FOR_RUNTIME"]
                ),
            )
        )
    ).all()
    ready_to_resume = len(remaining) == 0
    if ready_to_resume:
        try:
            from app.workers.investigation_worker import enqueue_investigation

            await enqueue_investigation(task.investigation_id)
        except Exception as exc:  # noqa: BLE001
            import structlog

            structlog.get_logger().warning(
                "external_task_resume_enqueue_skipped",
                investigation_id=str(task.investigation_id),
                error=str(exc),
            )

    return {
        "task_id": task.task_id,
        "status": task.status,
        "evidence_refs": task.evidence_refs,
        "ready_to_resume": ready_to_resume,
    }


async def report_external_task_failure(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    task_id: str,
    holder_id: str,
    actor_id: UUID,
    error_code: str,
    message: str,
) -> dict[str, Any]:
    """Record explicit failure for an external agent task."""
    task = (
        await session.execute(
            select(InvestigationTaskRecord).where(
                InvestigationTaskRecord.workspace_id == workspace_id,
                InvestigationTaskRecord.task_id == task_id,
            )
        )
    ).scalar_one_or_none()
    if task is None:
        raise NotFoundError(f"Task '{task_id}' not found")

    findings = dict(task.findings_json or {})
    findings["external_error"] = {
        "holder_id": holder_id,
        "error_code": redact_text(error_code),
        "message": redact_text(message),
    }
    task.findings_json = findings
    task.status = "FAILED"
    flag_modified(task, "findings_json")

    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=actor_id,
        action="external_task.failed",
        target_type="investigation_task",
        target_id=task_id,
        metadata={"error_code": error_code},
    )
    await session.commit()
    return {"task_id": task.task_id, "status": task.status}
