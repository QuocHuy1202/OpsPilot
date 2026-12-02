"""Workspace-scoped Phase 11 AI Runtime health & External Task orchestration API."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.external_tasks.service import (
    claim_external_task,
    get_external_task_context,
    list_pending_external_tasks,
    report_external_task_failure,
    submit_external_task_result,
)
from app.agent.runtime.contracts import AgentTaskResult, RuntimeHealth
from app.agent.runtime.registry import get_runtime_registry
from app.core.deps import require_workspace_role
from app.db.models import InvestigationTaskRecord, WorkspaceMember
from app.db.session import get_db_session

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["runtimes"])


class ClaimTaskIn(BaseModel):
    """Request to claim an external task."""

    holder_id: str = Field(min_length=2, max_length=128)
    lease_seconds: int = Field(default=180, ge=30, le=600)


class FailTaskIn(BaseModel):
    """Request to report failure on an external task."""

    holder_id: str = Field(min_length=2, max_length=128)
    error_code: str = Field(min_length=2, max_length=64)
    message: str = Field(min_length=1, max_length=1000)


class SubmitTaskIn(BaseModel):
    """Request wrapping untrusted AgentTaskResult from external runtime."""

    holder_id: str = Field(min_length=2, max_length=128)
    result: AgentTaskResult


@router.get("/runtimes", response_model=list[RuntimeHealth])
async def list_workspace_runtimes(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RuntimeHealth]:
    """Return probed health and capabilities for all Phase 11 AI runtimes."""
    tasks = list(
        (
            await session.execute(
                select(InvestigationTaskRecord.status).where(
                    InvestigationTaskRecord.workspace_id == workspace_id
                )
            )
        ).scalars()
    )
    active = sum(1 for st in tasks if st in ("CLAIMED", "RUNNING"))
    pending = sum(1 for st in tasks if st in ("PENDING", "WAITING_FOR_USER", "WAITING_FOR_RUNTIME"))
    return await get_runtime_registry().list_health(active_tasks=active, pending_tasks=pending)


@router.get("/external-tasks/pending", response_model=list[dict[str, Any]])
async def get_pending_tasks(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    investigation_id: Annotated[UUID | None, Query()] = None,
) -> list[dict[str, Any]]:
    """List pending external tasks in the workspace."""
    return await list_pending_external_tasks(session, workspace_id, investigation_id)


@router.post("/external-tasks/{task_id}/claim", response_model=dict[str, Any])
async def claim_task_endpoint(
    workspace_id: UUID,
    task_id: str,
    payload: ClaimTaskIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Atomically claim a pending external task."""
    return await claim_external_task(
        session,
        workspace_id=workspace_id,
        task_id=task_id,
        holder_id=payload.holder_id,
        actor_id=member.user_id,
        lease_seconds=payload.lease_seconds,
    )


@router.get("/external-tasks/{task_id}/context", response_model=dict[str, Any])
async def get_task_context_endpoint(
    workspace_id: UUID,
    task_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Fetch bounded symptom-only context for an external task."""
    return await get_external_task_context(session, workspace_id=workspace_id, task_id=task_id)


@router.post("/external-tasks/{task_id}/submit", response_model=dict[str, Any])
async def submit_task_endpoint(
    workspace_id: UUID,
    task_id: str,
    payload: SubmitTaskIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Validate and persist an external agent task result."""
    return await submit_external_task_result(
        session,
        workspace_id=workspace_id,
        task_id=task_id,
        holder_id=payload.holder_id,
        actor_id=member.user_id,
        result=payload.result,
    )


@router.post("/external-tasks/{task_id}/fail", response_model=dict[str, Any])
async def fail_task_endpoint(
    workspace_id: UUID,
    task_id: str,
    payload: FailTaskIn,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Record external task failure."""
    return await report_external_task_failure(
        session,
        workspace_id=workspace_id,
        task_id=task_id,
        holder_id=payload.holder_id,
        actor_id=member.user_id,
        error_code=payload.error_code,
        message=payload.message,
    )
