"""Workspace, project, and service endpoints with workspace-level RBAC."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, require_workspace_role
from app.db.models import User, WorkspaceMember
from app.db.session import get_db_session
from app.schemas.incident import DashboardSummaryOut
from app.schemas.workspace import ProjectCreate, ProjectOut, ServiceCreate, ServiceOut, WorkspaceOut
from app.services.incident_service import get_workspace_summary
from app.services.workspace_service import (
    create_project,
    create_service,
    list_projects,
    list_services,
    list_user_workspaces,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceOut])
async def get_workspaces(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[WorkspaceOut]:
    """List workspaces accessible to the authenticated user."""
    return await list_user_workspaces(session, current_user.id)


@router.get("/{workspace_id}/summary", response_model=DashboardSummaryOut)
async def get_summary(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DashboardSummaryOut:
    """Return database-backed counts for the workspace dashboard."""
    return await get_workspace_summary(session, workspace_id)


@router.get("/{workspace_id}/projects", response_model=list[ProjectOut])
async def get_projects(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProjectOut]:
    """List projects in the authorized workspace."""
    return await list_projects(session, workspace_id)


@router.post(
    "/{workspace_id}/projects",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_project(
    workspace_id: UUID,
    payload: ProjectCreate,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectOut:
    """Create a project inside the authorized workspace."""
    return await create_project(
        session,
        workspace_id=workspace_id,
        owner_id=member.user_id,
        payload=payload,
    )


@router.get("/{workspace_id}/services", response_model=list[ServiceOut])
async def get_services(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ServiceOut]:
    """List services in the authorized workspace."""
    return await list_services(session, workspace_id)


@router.post(
    "/{workspace_id}/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
)
async def post_service(
    workspace_id: UUID,
    payload: ServiceCreate,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ServiceOut:
    """Create a service inside the authorized workspace."""
    return await create_service(session, workspace_id=workspace_id, payload=payload)
