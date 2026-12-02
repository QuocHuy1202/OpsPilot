"""Workspace-scoped REST APIs for External Project Integration & Local Project Connector."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.models import (
    ExternalProjectRecord,
    ProjectConnectorSessionRecord,
    WorkspaceMember,
)
from app.db.session import get_db_session
from app.projects.contracts import (
    ConnectorHeartbeatRequest,
    ExternalProjectResponse,
    ProjectConnectorSessionResponse,
    RegisterExternalProjectRequest,
    SyncExternalProjectPayload,
)
from app.projects.service import (
    disconnect_external_project,
    execute_project_tool,
    record_connector_heartbeat,
    register_external_project,
    sync_external_project,
    to_connector_out,
    to_external_project_out,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/external-projects", tags=["external-projects"]
)


@router.get("", response_model=list[ExternalProjectResponse])
async def api_list_external_projects(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ExternalProjectResponse]:
    rows = (
        (
            await session.execute(
                select(ExternalProjectRecord)
                .where(ExternalProjectRecord.workspace_id == workspace_id)
                .order_by(ExternalProjectRecord.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [to_external_project_out(r) for r in rows]


@router.post("", response_model=ExternalProjectResponse)
async def api_register_external_project(
    workspace_id: UUID,
    payload: RegisterExternalProjectRequest,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ExternalProjectResponse:
    return await register_external_project(
        session,
        workspace_id=workspace_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.post("/{project_id}/sync", response_model=ExternalProjectResponse)
async def api_sync_external_project(
    workspace_id: UUID,
    project_id: UUID,
    payload: SyncExternalProjectPayload,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ExternalProjectResponse:
    return await sync_external_project(
        session,
        workspace_id=workspace_id,
        project_id=project_id,
        actor_id=member.user_id,
        payload=payload,
    )


@router.post("/{project_id}/test")
async def api_test_external_project(
    workspace_id: UUID,
    project_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    proj = (
        await session.execute(
            select(ExternalProjectRecord).where(
                ExternalProjectRecord.id == project_id,
                ExternalProjectRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError("External project not found")
    connector = (
        await session.execute(
            select(ProjectConnectorSessionRecord)
            .where(ProjectConnectorSessionRecord.workspace_id == workspace_id)
            .order_by(ProjectConnectorSessionRecord.last_heartbeat_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return {
        "project_id": str(proj.id),
        "project_status": proj.status,
        "connector_status": connector.status if connector else "DISCONNECTED",
        "last_synced_at": proj.last_synced_at.isoformat() if proj.last_synced_at else None,
    }


@router.post("/{project_id}/disconnect", response_model=ExternalProjectResponse)
async def api_disconnect_external_project(
    workspace_id: UUID,
    project_id: UUID,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ExternalProjectResponse:
    return await disconnect_external_project(
        session,
        workspace_id=workspace_id,
        project_id=project_id,
        actor_id=member.user_id,
    )


@router.post("/connector/heartbeat", response_model=ProjectConnectorSessionResponse)
async def api_connector_heartbeat(
    workspace_id: UUID,
    payload: ConnectorHeartbeatRequest,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectConnectorSessionResponse:
    return await record_connector_heartbeat(session, workspace_id=workspace_id, payload=payload)


@router.get("/connector/status", response_model=list[ProjectConnectorSessionResponse])
async def api_connector_status(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProjectConnectorSessionResponse]:
    rows = (
        (
            await session.execute(
                select(ProjectConnectorSessionRecord)
                .where(ProjectConnectorSessionRecord.workspace_id == workspace_id)
                .order_by(ProjectConnectorSessionRecord.last_heartbeat_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [to_connector_out(r) for r in rows]


@router.post("/{project_id}/tools/{tool_name}")
async def api_run_project_tool(
    workspace_id: UUID,
    project_id: UUID,
    tool_name: str,
    args: dict[str, Any],
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    return await execute_project_tool(
        session,
        workspace_id=workspace_id,
        project_id=project_id,
        tool_name=tool_name,
        args=args,
    )
