"""Workspace-scoped incident endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_workspace_role
from app.db.models import WorkspaceMember
from app.db.session import get_db_session
from app.schemas.incident import IncidentCreate, IncidentOut
from app.services.incident_service import create_incident, list_incidents

router = APIRouter(prefix="/workspaces/{workspace_id}/incidents", tags=["incidents"])


@router.get("", response_model=list[IncidentOut])
async def get_incidents(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[IncidentOut]:
    """List incidents scoped to the authorized workspace."""
    return await list_incidents(session, workspace_id)


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
async def post_incident(
    workspace_id: UUID,
    payload: IncidentCreate,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> IncidentOut:
    """Create a manual incident inside the authorized workspace."""
    return await create_incident(session, workspace_id=workspace_id, payload=payload)
