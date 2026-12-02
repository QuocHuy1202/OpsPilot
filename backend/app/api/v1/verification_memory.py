"""Workspace-scoped Phase 7 Verification & Long-term Memory REST APIs."""

from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.verification.contracts import BaselineSnapshot, VerificationRequest
from app.agent.workers.verification_agent import run_verification_workflow
from app.core.config import get_settings
from app.core.deps import require_workspace_role
from app.core.exceptions import ConflictError, NotFoundError
from app.core.redaction import redact_dict
from app.db.models import (
    Incident,
    Investigation,
    InvestigationEvent,
    MemoryFeedbackRecord,
    MemoryRecordDB,
    RCAReportRecord,
    RemediationExecutionRecord,
    VerificationRunRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session
from app.memory.contracts import (
    FeedbackCategory,
    MemoryProvenance,
    MemoryRecord,
    MemoryRetrievalQuery,
    MemoryType,
)
from app.memory.extraction import extract_memories_from_outcome
from app.memory.retrieval import retrieve_memories
from app.observability.metrics import (
    MEMORY_EXTRACTIONS_TOTAL,
    MEMORY_FEEDBACK_TOTAL,
    MEMORY_RETRIEVALS_TOTAL,
    VERIFICATION_RUNS_TOTAL,
)
from app.services.observability_service import record_audit_log

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["verification-memory"])


class VerificationTriggerIn(BaseModel):
    """Optional observation snapshots or window parameters for verification."""

    degraded_baseline: BaselineSnapshot | None = None
    healthy_baseline: BaselineSnapshot | None = None
    post_observations: list[BaselineSnapshot] = Field(default_factory=list)
    min_samples: int = Field(default=10, ge=1, le=500)
    required_stable_windows: int = Field(default=1, ge=1, le=5)


class MemorySearchIn(BaseModel):
    """Workspace-scoped memory search query."""

    query_text: str = Field(min_length=2, max_length=500)
    service_name: str | None = None
    memory_types: list[MemoryType] = Field(
        default_factory=lambda: ["EPISODIC", "SEMANTIC", "PROCEDURAL"]  # type: ignore[arg-type]
    )
    include_unverified: bool = True
    top_k: int = Field(default=5, ge=1, le=20)


class MemoryFeedbackIn(BaseModel):
    """Structured usefulness feedback on a memory record."""

    category: FeedbackCategory
    comment: str = Field(default="", max_length=500)


class MemoryReviewIn(BaseModel):
    """Human review decision for a generated memory or runbook."""

    status: str = Field(pattern="^(VERIFIED|REJECTED)$")


def _db_to_memory(row: MemoryRecordDB) -> MemoryRecord:
    return MemoryRecord(
        memory_id=row.memory_id,
        workspace_id=str(row.workspace_id),
        service_name=row.service_name,
        memory_type=row.memory_type,
        title=row.title,
        summary=row.summary,
        symptoms=list(row.symptoms_json),
        root_cause_summary=row.root_cause_summary,
        remediation_action_id=row.remediation_action_id,
        outcome_label=row.outcome_label,
        status=row.status,
        content_version=row.content_version,
        content_hash=row.content_hash,
        provenance=MemoryProvenance.model_validate(row.provenance_json),
        content_json=dict(row.content_json),
        created_at=row.created_at,
        last_validated_at=row.last_validated_at,
    )


async def _emit_event(
    session: AsyncSession,
    workspace_id: UUID,
    investigation_id: UUID,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    max_seq = (
        await session.execute(
            select(func.max(InvestigationEvent.sequence)).where(
                InvestigationEvent.investigation_id == investigation_id
            )
        )
    ).scalar_one()
    session.add(
        InvestigationEvent(
            investigation_id=investigation_id,
            workspace_id=workspace_id,
            sequence=int(max_seq or 0) + 1,
            event_type=event_type,
            payload=redact_dict(payload),
        )
    )
    await session.flush()


@router.post(
    "/investigations/{investigation_id}/verification",
    response_model=dict[str, Any],
    status_code=status.HTTP_201_CREATED,
)
async def run_investigation_verification(
    workspace_id: UUID,
    investigation_id: UUID,
    payload: VerificationTriggerIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Run post-remediation verification and idempotent memory extraction."""
    inv = (
        await session.execute(
            select(Investigation).where(
                Investigation.id == investigation_id,
                Investigation.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError("Investigation not found in this workspace")

    incident = (
        await session.execute(select(Incident).where(Incident.id == inv.incident_id))
    ).scalar_one()

    rca_row = (
        (
            await session.execute(
                select(RCAReportRecord)
                .where(
                    RCAReportRecord.investigation_id == investigation_id,
                    RCAReportRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReportRecord.report_version.desc())
            )
        )
        .scalars()
        .first()
    )
    if rca_row is None:
        raise ConflictError("Cannot verify investigation without an RCA report")

    exec_row = (
        (
            await session.execute(
                select(RemediationExecutionRecord)
                .where(
                    RemediationExecutionRecord.investigation_id == investigation_id,
                    RemediationExecutionRecord.workspace_id == workspace_id,
                )
                .order_by(RemediationExecutionRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    rem_report = dict(exec_row.report_json) if exec_row else {}

    await _emit_event(
        session,
        workspace_id,
        investigation_id,
        "verification.started",
        {"investigation_id": str(investigation_id)},
    )

    ver_report = await run_verification_workflow(
        request=VerificationRequest(
            workspace_id=workspace_id,
            investigation_id=investigation_id,
            incident_id=inv.incident_id,
            rca_report=rca_row.report_json,
            remediation_report=rem_report,
            degraded_baseline=payload.degraded_baseline,
            healthy_baseline=payload.healthy_baseline,
            post_observations=payload.post_observations,
        ),
        min_samples=payload.min_samples,
        required_stable_windows=payload.required_stable_windows,
    )
    VERIFICATION_RUNS_TOTAL.labels(classification=ver_report.recovery.classification).inc()

    run_rec = VerificationRunRecord(
        run_id=ver_report.run_id,
        workspace_id=workspace_id,
        investigation_id=investigation_id,
        incident_id=inv.incident_id,
        execution_id=ver_report.verification_plan.remediation_execution_id,
        recovery_classification=ver_report.recovery.classification,
        regression_classification=ver_report.regression.classification,
        critic_verdict=ver_report.critic_review.verdict,
        eligible_for_closure=ver_report.resolution_recommendation.eligible_for_closure,
        report_json=ver_report.model_dump(mode="json"),
        initiated_by=member.user_id,
    )
    session.add(run_rec)

    if ver_report.resolution_recommendation.eligible_for_closure:
        incident.status = "resolution_recommended"
        await _emit_event(
            session,
            workspace_id,
            investigation_id,
            "incident.resolution.recommended",
            {"incident_id": str(incident.id), "run_id": ver_report.run_id},
        )
    elif ver_report.rollback_recommendation.recommended:
        await _emit_event(
            session,
            workspace_id,
            investigation_id,
            "verification.rollback.recommended",
            {"run_id": ver_report.run_id, "reason": ver_report.rollback_recommendation.reason},
        )

    # Idempotent memory extraction from finalized outcome
    extracted = extract_memories_from_outcome(
        workspace_id=str(workspace_id),
        project_id=str(inv.project_id),
        incident={"id": str(incident.id), "title": incident.title},
        investigation={"id": str(inv.id)},
        rca_report=rca_row.report_json,
        remediation_report=rem_report,
        verification_report=ver_report.model_dump(mode="json"),
    )
    created_memory_ids: list[str] = []
    for mem in extracted:
        existing_hash = (
            await session.execute(
                select(MemoryRecordDB).where(
                    MemoryRecordDB.workspace_id == workspace_id,
                    MemoryRecordDB.content_hash == mem.content_hash,
                )
            )
        ).scalar_one_or_none()
        if existing_hash is not None:
            continue
        session.add(
            MemoryRecordDB(
                memory_id=mem.memory_id,
                workspace_id=workspace_id,
                service_name=mem.service_name,
                memory_type=mem.memory_type,
                title=mem.title,
                summary=mem.summary,
                root_cause_summary=mem.root_cause_summary,
                remediation_action_id=mem.remediation_action_id,
                outcome_label=mem.outcome_label,
                status=mem.status,
                content_version=mem.content_version,
                content_hash=mem.content_hash,
                symptoms_json=mem.symptoms,
                provenance_json=mem.provenance.model_dump(mode="json"),
                content_json=mem.content_json,
            )
        )
        created_memory_ids.append(mem.memory_id)
        MEMORY_EXTRACTIONS_TOTAL.labels(memory_type=mem.memory_type, status=mem.status).inc()

    await _emit_event(
        session,
        workspace_id,
        investigation_id,
        "verification.completed",
        {
            "run_id": ver_report.run_id,
            "classification": ver_report.recovery.classification,
            "extracted_memories": created_memory_ids,
        },
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="verification.completed",
        target_type="verification_run",
        target_id=ver_report.run_id,
        metadata={"classification": ver_report.recovery.classification},
    )
    await session.commit()

    return {
        "verification_report": ver_report.model_dump(mode="json"),
        "extracted_memory_ids": created_memory_ids,
    }


@router.get("/investigations/{investigation_id}/verification", response_model=dict[str, Any])
async def get_investigation_verification(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return latest verification run and report for an investigation."""
    row = (
        (
            await session.execute(
                select(VerificationRunRecord)
                .where(
                    VerificationRunRecord.investigation_id == investigation_id,
                    VerificationRunRecord.workspace_id == workspace_id,
                )
                .order_by(VerificationRunRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    return {
        "investigation_id": str(investigation_id),
        "has_verification": row is not None,
        "latest_report": row.report_json if row else None,
    }


@router.get("/verification/runs/{run_id}/report", response_model=dict[str, Any])
async def get_verification_report(
    workspace_id: UUID,
    run_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return immutable VerificationReport by run_id."""
    row = (
        await session.execute(
            select(VerificationRunRecord).where(
                VerificationRunRecord.run_id == run_id,
                VerificationRunRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Verification run not found in this workspace")
    return dict(row.report_json)


@router.post("/incidents/{incident_id}/confirm-closure", response_model=dict[str, Any])
async def confirm_incident_closure(
    workspace_id: UUID,
    incident_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Human-confirmed incident closure requiring a passing VERIFIED_RECOVERED report."""
    inc = (
        await session.execute(
            select(Incident).where(
                Incident.id == incident_id, Incident.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if inc is None:
        raise NotFoundError("Incident not found in this workspace")

    ver_row = (
        (
            await session.execute(
                select(VerificationRunRecord)
                .where(
                    VerificationRunRecord.incident_id == incident_id,
                    VerificationRunRecord.workspace_id == workspace_id,
                    VerificationRunRecord.eligible_for_closure.is_(True),
                )
                .order_by(VerificationRunRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    if ver_row is None:
        raise ConflictError(
            "Incident cannot be closed without an eligible VERIFIED_RECOVERED report"
        )

    inc.status = "resolved"
    inc.closed_at = datetime.now(UTC)
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="incident.resolved",
        target_type="incident",
        target_id=str(inc.id),
        metadata={"verification_run_id": ver_row.run_id},
    )
    await session.commit()
    return {
        "incident_id": str(inc.id),
        "status": inc.status,
        "closed_at": inc.closed_at.isoformat(),
    }


@router.get("/memory", response_model=list[dict[str, Any]])
async def list_workspace_memories(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    memory_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    """List workspace-scoped operational memories."""
    stmt = select(MemoryRecordDB).where(MemoryRecordDB.workspace_id == workspace_id)
    if memory_type:
        stmt = stmt.where(MemoryRecordDB.memory_type == memory_type)
    rows = (
        (await session.execute(stmt.order_by(MemoryRecordDB.created_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return [_db_to_memory(r).model_dump(mode="json") for r in rows]


@router.post("/memory/search", response_model=dict[str, Any])
async def search_workspace_memories(
    workspace_id: UUID,
    payload: MemorySearchIn,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Search workspace-scoped memories using lexical FTS or hybrid retrieval."""
    rows = (
        (
            await session.execute(
                select(MemoryRecordDB)
                .where(MemoryRecordDB.workspace_id == workspace_id)
                .order_by(MemoryRecordDB.created_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    candidates = [_db_to_memory(r) for r in rows]
    res = await retrieve_memories(
        query=MemoryRetrievalQuery(
            workspace_id=str(workspace_id),
            query_text=payload.query_text,
            service_name=payload.service_name,
            memory_types=payload.memory_types,
            include_unverified=payload.include_unverified,
            top_k=min(payload.top_k, get_settings().memory_retrieval_top_k),
        ),
        candidates=candidates,
    )
    MEMORY_RETRIEVALS_TOTAL.labels(mode=res.retrieval_mode).inc()
    return res.model_dump(mode="json")


@router.get("/memory/{memory_id}/provenance", response_model=dict[str, Any])
async def get_memory_provenance(
    workspace_id: UUID,
    memory_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return provenance metadata for a memory record."""
    row = (
        await session.execute(
            select(MemoryRecordDB).where(
                MemoryRecordDB.memory_id == memory_id,
                MemoryRecordDB.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Memory record not found in this workspace")
    return dict(row.provenance_json)


@router.post("/memory/{memory_id}/feedback", response_model=dict[str, Any])
async def submit_memory_feedback(
    workspace_id: UUID,
    memory_id: str,
    payload: MemoryFeedbackIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Record structured usefulness feedback on a memory record."""
    row = (
        await session.execute(
            select(MemoryRecordDB).where(
                MemoryRecordDB.memory_id == memory_id,
                MemoryRecordDB.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Memory record not found in this workspace")
    session.add(
        MemoryFeedbackRecord(
            memory_id=memory_id,
            workspace_id=workspace_id,
            category=payload.category,
            comment=payload.comment,
            submitted_by=member.user_id,
        )
    )
    MEMORY_FEEDBACK_TOTAL.labels(category=payload.category).inc()
    await session.commit()
    return {"memory_id": memory_id, "category": payload.category, "status": "recorded"}


@router.post("/memory/{memory_id}/review", response_model=dict[str, Any])
async def review_memory_record(
    workspace_id: UUID,
    memory_id: str,
    payload: MemoryReviewIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Promote or reject a generated memory or procedural runbook."""
    row = (
        await session.execute(
            select(MemoryRecordDB).where(
                MemoryRecordDB.memory_id == memory_id,
                MemoryRecordDB.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Memory record not found in this workspace")
    row.status = payload.status
    row.last_validated_at = datetime.now(UTC)
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action=f"memory.reviewed.{payload.status.lower()}",
        target_type="memory_record",
        target_id=memory_id,
    )
    await session.commit()
    return {"memory_id": memory_id, "status": row.status}


@router.post("/memory/{memory_id}/archive", response_model=dict[str, Any])
async def archive_memory_record(
    workspace_id: UUID,
    memory_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Archive a memory record so it is excluded from active retrieval."""
    row = (
        await session.execute(
            select(MemoryRecordDB).where(
                MemoryRecordDB.memory_id == memory_id,
                MemoryRecordDB.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Memory record not found in this workspace")
    row.status = "ARCHIVED"
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="memory.archived",
        target_type="memory_record",
        target_id=memory_id,
    )
    await session.commit()
    return {"memory_id": memory_id, "status": "ARCHIVED"}


@router.delete("/memory/{memory_id}", response_model=dict[str, Any])
async def delete_memory_record(
    workspace_id: UUID,
    memory_id: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Delete a workspace-scoped memory record (audit trail preserved)."""
    row = (
        await session.execute(
            select(MemoryRecordDB).where(
                MemoryRecordDB.memory_id == memory_id,
                MemoryRecordDB.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Memory record not found in this workspace")
    await session.delete(row)
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="memory.deleted",
        target_type="memory_record",
        target_id=memory_id,
    )
    await session.commit()
    return {"memory_id": memory_id, "deleted": True}


@router.get("/runbooks", response_model=list[dict[str, Any]])
async def list_workspace_runbooks(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """List workspace-scoped procedural runbooks."""
    rows = (
        (
            await session.execute(
                select(MemoryRecordDB)
                .where(
                    MemoryRecordDB.workspace_id == workspace_id,
                    MemoryRecordDB.memory_type == "PROCEDURAL",
                )
                .order_by(MemoryRecordDB.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [_db_to_memory(r).model_dump(mode="json") for r in rows]
