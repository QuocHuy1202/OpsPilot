"""Workspace-scoped Multi-Agent Investigation REST & SSE endpoints."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.registry import get_agent_registry
from app.agent.runtime.contracts import RuntimeExecutionMode
from app.agent.runtime.registry import get_runtime_registry
from app.core.config import get_settings
from app.core.deps import require_workspace_role
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models import (
    Incident,
    Investigation,
    InvestigationEvent,
    InvestigationTaskRecord,
    RCAHypothesisEvidenceRecord,
    RCAHypothesisRecord,
    RCAReportRecord,
    RCAReviewRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session, get_session_factory
from app.services.observability_service import record_audit_log
from app.workers.investigation_worker import enqueue_investigation

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["investigations"])


class InvestigationCreateIn(BaseModel):
    """Create a Multi-Agent investigation for an incident."""

    objective: str = Field(default="", max_length=1000)
    execution_mode: RuntimeExecutionMode = "deterministic_test"


class InvestigationOut(BaseModel):
    """Investigation summary & results."""

    id: UUID
    workspace_id: UUID
    project_id: UUID
    service_id: UUID | None
    incident_id: UUID
    agent_run_id: UUID | None
    initiated_by: UUID
    status: str
    objective: str
    execution_mode: str
    plan_version: int
    investigation_plan: list[str]
    summary: str
    candidate_explanations: list[str]
    contradictions: list[str]
    unresolved_questions: list[str]
    critic_findings: dict[str, Any]
    budget_snapshot: dict[str, Any]
    error_message: str | None
    started_at: datetime | None
    ended_at: datetime | None
    created_at: datetime


class InvestigationTaskOut(BaseModel):
    """Persisted specialist task record."""

    id: UUID
    task_id: str
    assigned_agent_id: str
    objective: str
    status: str
    tool_calls_used: int
    llm_calls_used: int
    tokens_used: int
    estimated_cost_usd: float
    findings_json: dict[str, Any]
    evidence_refs: list[str]
    created_at: datetime


class InvestigationEventOut(BaseModel):
    """Ordered timeline event."""

    id: UUID
    sequence: int
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


def _to_inv_out(inv: Investigation) -> InvestigationOut:
    return InvestigationOut(
        id=inv.id,
        workspace_id=inv.workspace_id,
        project_id=inv.project_id,
        service_id=inv.service_id,
        incident_id=inv.incident_id,
        agent_run_id=inv.agent_run_id,
        initiated_by=inv.initiated_by,
        status=inv.status,
        objective=inv.objective,
        execution_mode=inv.execution_mode,
        plan_version=inv.plan_version,
        investigation_plan=inv.investigation_plan,
        summary=inv.summary,
        candidate_explanations=inv.candidate_explanations,
        contradictions=inv.contradictions,
        unresolved_questions=inv.unresolved_questions,
        critic_findings=inv.critic_findings,
        budget_snapshot=inv.budget_snapshot,
        error_message=inv.error_message,
        started_at=inv.started_at,
        ended_at=inv.ended_at,
        created_at=inv.created_at,
    )


async def _get_scoped_investigation(
    session: AsyncSession, workspace_id: UUID, investigation_id: UUID
) -> Investigation:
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
    return inv


@router.get("/agents", response_model=list[dict[str, Any]])
async def list_registered_agents(
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> list[dict[str, Any]]:
    """List registered Multi-Agent catalog definitions and tool allowlists."""
    return [a.model_dump() for a in get_agent_registry().list_agents()]


@router.post(
    "/incidents/{incident_id}/investigations",
    response_model=InvestigationOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_investigation(
    workspace_id: UUID,
    incident_id: UUID,
    payload: InvestigationCreateIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InvestigationOut:
    """Queue a durable Multi-Agent investigation for an incident."""
    incident = (
        await session.execute(
            select(Incident).where(
                Incident.id == incident_id,
                Incident.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise NotFoundError("Incident not found in this workspace")

    if payload.execution_mode == "litellm":
        settings = get_settings()
        if not settings.llm_model or (
            settings.llm_provider.lower() not in ("ollama", "ollama_chat")
            and not settings.llm_api_key
        ):
            raise ConflictError("LLM_MODEL or LLM_API_KEY is not configured for litellm mode")
    elif payload.execution_mode in (
        "antigravity_interactive",
        "antigravity_delegated",
        "codex_app_server",
    ):
        health = await get_runtime_registry().get(payload.execution_mode).check_health()
        if health.status not in ("READY", "INTERACTIVE_READY", "AUTONOMOUS_READY", "MCP_CONNECTED"):
            raise ConflictError(
                f"Runtime '{payload.execution_mode}' is {health.status}: "
                f"{health.error_message or health.setup_instructions}"
            )

    objective = (
        payload.objective.strip()
        or f"Investigate incident: {incident.title}. {incident.description}"
    )
    initial_status = (
        "WAITING_FOR_USER"
        if payload.execution_mode == "antigravity_interactive"
        else (
            "WAITING_FOR_RUNTIME"
            if payload.execution_mode in ("antigravity_delegated", "codex_app_server")
            else "QUEUED"
        )
    )
    inv = Investigation(
        workspace_id=workspace_id,
        project_id=incident.project_id,
        service_id=incident.service_id,
        incident_id=incident.id,
        initiated_by=member.user_id,
        status=initial_status,
        objective=objective[:1000],
        execution_mode=payload.execution_mode,
        thread_id=f"inv_{uuid4().hex}",
    )
    session.add(inv)
    await session.flush()

    if payload.execution_mode in (
        "antigravity_interactive",
        "antigravity_delegated",
        "codex_app_server",
    ):
        for idx, agent_id in enumerate(("metrics_agent", "log_agent", "database_agent"), start=1):
            session.add(
                InvestigationTaskRecord(
                    workspace_id=workspace_id,
                    investigation_id=inv.id,
                    task_id=f"ext_{inv.id.hex[:8]}_{idx}",
                    fingerprint=f"ext:{inv.id.hex[:8]}:{agent_id}",
                    assigned_agent_id=agent_id,
                    objective=objective[:500],
                    status="PENDING",
                    findings_json={"runtime_mode": payload.execution_mode},
                    evidence_refs=[],
                )
            )

    session.add(
        InvestigationEvent(
            investigation_id=inv.id,
            workspace_id=workspace_id,
            sequence=1,
            event_type="investigation.created",
            payload={"incident_id": str(incident.id), "execution_mode": payload.execution_mode},
        )
    )
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="investigation.created",
        target_type="investigation",
        target_id=str(inv.id),
    )
    await session.commit()
    if inv.execution_mode in ("deterministic_test", "litellm"):
        await enqueue_investigation(inv.id)
    return _to_inv_out(inv)


@router.get("/investigations", response_model=list[InvestigationOut])
async def list_investigations(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[InvestigationOut]:
    """List workspace investigations."""
    rows = (
        (
            await session.execute(
                select(Investigation)
                .where(Investigation.workspace_id == workspace_id)
                .order_by(Investigation.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return [_to_inv_out(r) for r in rows]


@router.get("/investigations/{investigation_id}", response_model=InvestigationOut)
async def get_investigation(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InvestigationOut:
    """Get investigation status, plan, critic findings, and budget snapshot."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    return _to_inv_out(inv)


@router.get("/investigations/{investigation_id}/agents", response_model=list[dict[str, Any]])
async def get_investigation_agents(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """Return all registered agents annotated with their status in this investigation."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    tasks = (
        (
            await session.execute(
                select(InvestigationTaskRecord).where(
                    InvestigationTaskRecord.investigation_id == inv.id
                )
            )
        )
        .scalars()
        .all()
    )
    by_agent = {t.assigned_agent_id: t for t in tasks}
    result: list[dict[str, Any]] = []
    for agent in get_agent_registry().list_agents():
        rec = by_agent.get(agent.agent_id)
        if agent.agent_id == "supervisor":
            status_val = "COMPLETED" if inv.plan_version > 0 else "NOT_STARTED"
        elif agent.agent_id == "critic_agent":
            status_val = "COMPLETED" if inv.critic_findings else "NOT_SELECTED"
        elif rec is not None:
            status_val = rec.status
        else:
            status_val = "NOT_SELECTED"
        result.append(
            {
                "agent_id": agent.agent_id,
                "name": agent.name,
                "model_role": agent.model_role,
                "status": status_val,
                "tool_calls_used": rec.tool_calls_used if rec else 0,
                "tokens_used": rec.tokens_used if rec else 0,
            }
        )
    return result


@router.get(
    "/investigations/{investigation_id}/tasks",
    response_model=list[InvestigationTaskOut],
)
async def get_investigation_tasks(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[InvestigationTaskOut]:
    """Return delegated specialist tasks and findings."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    rows = (
        (
            await session.execute(
                select(InvestigationTaskRecord)
                .where(InvestigationTaskRecord.investigation_id == inv.id)
                .order_by(InvestigationTaskRecord.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        InvestigationTaskOut(
            id=r.id,
            task_id=r.task_id,
            assigned_agent_id=r.assigned_agent_id,
            objective=r.objective,
            status=r.status,
            tool_calls_used=r.tool_calls_used,
            llm_calls_used=r.llm_calls_used,
            tokens_used=r.tokens_used,
            estimated_cost_usd=r.estimated_cost_usd,
            findings_json=r.findings_json,
            evidence_refs=r.evidence_refs,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/investigations/{investigation_id}/evidence", response_model=list[dict[str, Any]])
async def get_investigation_evidence(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """Return deduplicated evidence records collected during the investigation."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    return inv.evidence_records


@router.get(
    "/investigations/{investigation_id}/timeline",
    response_model=list[InvestigationEventOut],
)
async def get_investigation_timeline(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[InvestigationEventOut]:
    """Return ordered investigation timeline events."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    rows = (
        (
            await session.execute(
                select(InvestigationEvent)
                .where(InvestigationEvent.investigation_id == inv.id)
                .order_by(InvestigationEvent.sequence.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        InvestigationEventOut(
            id=r.id,
            sequence=r.sequence,
            event_type=r.event_type,
            payload=r.payload,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/investigations/{investigation_id}/events")
async def stream_investigation_events(
    workspace_id: UUID,
    investigation_id: UUID,
    request: Request,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    last_event_id: Annotated[int | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """Stream sanitized investigation events over Server-Sent Events with reconnect support."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    start_seq = int(last_event_id or 0)
    factory = get_session_factory()

    async def _event_stream() -> AsyncIterator[str]:
        cursor = start_seq
        for _ in range(120):
            if await request.is_disconnected():
                break
            async with factory() as s:
                events = (
                    (
                        await s.execute(
                            select(InvestigationEvent)
                            .where(
                                InvestigationEvent.investigation_id == inv.id,
                                InvestigationEvent.sequence > cursor,
                            )
                            .order_by(InvestigationEvent.sequence.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                for ev in events:
                    cursor = ev.sequence
                    data = json.dumps(
                        {
                            "sequence": ev.sequence,
                            "event_type": ev.event_type,
                            "payload": ev.payload,
                            "created_at": ev.created_at.isoformat(),
                        }
                    )
                    yield f"id: {ev.sequence}\nevent: {ev.event_type}\ndata: {data}\n\n"

                current_status = (
                    await s.execute(select(Investigation.status).where(Investigation.id == inv.id))
                ).scalar_one_or_none()
                if current_status in (
                    "COMPLETED",
                    "INCONCLUSIVE",
                    "FAILED",
                    "CANCELLED",
                    "BUDGET_EXCEEDED",
                ):
                    break
            await asyncio.sleep(0.5)

    return StreamingResponse(_event_stream(), media_type="text/event-stream")


@router.post("/investigations/{investigation_id}/cancel", response_model=InvestigationOut)
async def cancel_investigation(
    workspace_id: UUID,
    investigation_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InvestigationOut:
    """Request cooperative cancellation of a queued or running investigation."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    if inv.status in ("COMPLETED", "INCONCLUSIVE", "FAILED", "CANCELLED", "BUDGET_EXCEEDED"):
        raise ConflictError(f"Cannot cancel investigation in terminal status '{inv.status}'")

    inv.status = "CANCELLED" if inv.status in ("CREATED", "QUEUED") else "CANCELLING"
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="investigation.cancel_requested",
        target_type="investigation",
        target_id=str(inv.id),
    )
    await session.commit()
    return _to_inv_out(inv)


@router.post(
    "/investigations/{investigation_id}/resume",
    response_model=InvestigationOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def resume_investigation(
    workspace_id: UUID,
    investigation_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InvestigationOut:
    """Resume an interrupted investigation from its PostgreSQL checkpoint."""
    inv = await _get_scoped_investigation(session, workspace_id, investigation_id)
    if inv.status not in ("INTERRUPTED", "FAILED", "WAITING_FOR_USER", "WAITING_FOR_RUNTIME"):
        raise ConflictError(f"Cannot resume investigation in status '{inv.status}'")

    inv.status = "QUEUED"
    await record_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        action="investigation.resumed",
        target_type="investigation",
        target_id=str(inv.id),
    )
    await session.commit()
    await enqueue_investigation(inv.id)
    return _to_inv_out(inv)


@router.get("/investigations/{investigation_id}/rca", response_model=dict[str, Any])
async def get_investigation_rca(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return latest RCA summary, report, and Critic review for an investigation."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    report_row = (
        (
            await session.execute(
                select(RCAReportRecord)
                .where(
                    RCAReportRecord.investigation_id == investigation_id,
                    RCAReportRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReportRecord.report_version.desc(), RCAReportRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    review_row = (
        (
            await session.execute(
                select(RCAReviewRecord)
                .where(
                    RCAReviewRecord.investigation_id == investigation_id,
                    RCAReviewRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReviewRecord.created_at.desc())
            )
        )
        .scalars()
        .first()
    )
    return {
        "investigation_id": str(investigation_id),
        "has_rca": report_row is not None,
        "latest_report": report_row.report_json if report_row else None,
        "latest_review": review_row.review_json if review_row else None,
    }


@router.get(
    "/investigations/{investigation_id}/rca/hypotheses", response_model=list[dict[str, Any]]
)
async def list_rca_hypotheses(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """List ranked RCA hypotheses for an investigation."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    rows = (
        (
            await session.execute(
                select(RCAHypothesisRecord)
                .where(
                    RCAHypothesisRecord.investigation_id == investigation_id,
                    RCAHypothesisRecord.workspace_id == workspace_id,
                )
                .order_by(RCAHypothesisRecord.support_score.desc())
            )
        )
        .scalars()
        .all()
    )
    return [r.hypothesis_json for r in rows]


@router.get(
    "/investigations/{investigation_id}/rca/hypotheses/{hypothesis_id}",
    response_model=dict[str, Any],
)
async def get_rca_hypothesis_detail(
    workspace_id: UUID,
    investigation_id: UUID,
    hypothesis_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Get a single RCA hypothesis and its mapped evidence links."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    hyp_row = (
        (
            await session.execute(
                select(RCAHypothesisRecord)
                .where(
                    RCAHypothesisRecord.investigation_id == investigation_id,
                    RCAHypothesisRecord.workspace_id == workspace_id,
                    RCAHypothesisRecord.hypothesis_id == hypothesis_id,
                )
                .order_by(RCAHypothesisRecord.revision.desc())
            )
        )
        .scalars()
        .first()
    )
    if hyp_row is None:
        raise NotFoundError("RCA hypothesis not found")
    ev_rows = (
        (
            await session.execute(
                select(RCAHypothesisEvidenceRecord).where(
                    RCAHypothesisEvidenceRecord.investigation_id == investigation_id,
                    RCAHypothesisEvidenceRecord.workspace_id == workspace_id,
                    RCAHypothesisEvidenceRecord.hypothesis_id == hypothesis_id,
                )
            )
        )
        .scalars()
        .all()
    )
    return {
        "hypothesis": hyp_row.hypothesis_json,
        "evidence_links": [
            {
                "evidence_id": e.evidence_id,
                "relationship": e.relationship,
                "relevance_score": e.relevance_score,
                "quality_score": e.quality_score,
                "explanation": e.explanation,
            }
            for e in ev_rows
        ],
    }


@router.get("/investigations/{investigation_id}/rca/causal-graph", response_model=dict[str, Any])
async def get_rca_causal_graph(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return the validated causal graph from the latest RCA report."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    report_row = (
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
    if report_row is None:
        return {"nodes": [], "edges": [], "has_feedback_loop": False, "validation_errors": []}
    return dict(report_row.report_json.get("causal_graph") or {})


@router.get("/investigations/{investigation_id}/rca/timeline", response_model=list[dict[str, Any]])
async def get_rca_timeline(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """Return the normalized UTC incident timeline from the latest RCA report."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    report_row = (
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
    if report_row is None:
        return []
    return list(report_row.report_json.get("incident_timeline") or [])


@router.get("/investigations/{investigation_id}/rca/reports", response_model=list[dict[str, Any]])
async def list_rca_reports(
    workspace_id: UUID,
    investigation_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[dict[str, Any]]:
    """List immutable persisted RCA reports for an investigation."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    rows = (
        (
            await session.execute(
                select(RCAReportRecord)
                .where(
                    RCAReportRecord.investigation_id == investigation_id,
                    RCAReportRecord.workspace_id == workspace_id,
                )
                .order_by(RCAReportRecord.report_version.desc(), RCAReportRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [r.report_json for r in rows]


@router.get(
    "/investigations/{investigation_id}/rca/reports/{report_id}",
    response_model=dict[str, Any],
)
async def get_rca_report_detail(
    workspace_id: UUID,
    investigation_id: UUID,
    report_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Return a specific immutable RCA report snapshot."""
    await _get_scoped_investigation(session, workspace_id, investigation_id)
    row = (
        await session.execute(
            select(RCAReportRecord).where(
                RCAReportRecord.investigation_id == investigation_id,
                RCAReportRecord.workspace_id == workspace_id,
                RCAReportRecord.report_id == report_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("RCA report not found")
    return dict(row.report_json)
