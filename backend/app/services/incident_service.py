"""Incident management and workspace dashboard summary service."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models import AgentRun, Incident, Project, Service
from app.schemas.incident import DashboardSummaryOut, IncidentCreate, IncidentOut


def _to_incident_out(item: Incident) -> IncidentOut:
    return IncidentOut(
        id=item.id,
        workspace_id=item.workspace_id,
        project_id=item.project_id,
        service_id=item.service_id,
        fingerprint=item.fingerprint,
        severity=item.severity,
        status=item.status,
        title=item.title,
        description=item.description,
        opened_at=item.opened_at,
        closed_at=item.closed_at,
    )


async def list_incidents(session: AsyncSession, workspace_id: UUID) -> list[IncidentOut]:
    """List incidents scoped to a workspace."""
    stmt = (
        select(Incident)
        .where(Incident.workspace_id == workspace_id)
        .order_by(Incident.opened_at.desc())
    )
    items = (await session.execute(stmt)).scalars().all()
    return [_to_incident_out(item) for item in items]


async def create_incident(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    payload: IncidentCreate,
) -> IncidentOut:
    """Create a manual incident inside the authorized workspace."""
    project = (
        await session.execute(
            select(Project).where(
                Project.id == payload.project_id,
                Project.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if project is None:
        raise NotFoundError("Project not found in this workspace")

    if payload.service_id is not None:
        service = (
            await session.execute(
                select(Service).where(
                    Service.id == payload.service_id,
                    Service.workspace_id == workspace_id,
                )
            )
        ).scalar_one_or_none()
        if service is None:
            raise NotFoundError("Service not found in this workspace")

    incident = Incident(
        workspace_id=workspace_id,
        project_id=project.id,
        service_id=payload.service_id,
        fingerprint=payload.fingerprint,
        severity=payload.severity,
        status="open",
        title=payload.title,
        description=payload.description,
    )
    session.add(incident)
    await session.flush()
    return _to_incident_out(incident)


async def get_workspace_summary(
    session: AsyncSession,
    workspace_id: UUID,
) -> DashboardSummaryOut:
    """Compute real database counts for the workspace dashboard."""
    project_count = (
        await session.execute(
            select(func.count(Project.id)).where(Project.workspace_id == workspace_id)
        )
    ).scalar_one()
    service_count = (
        await session.execute(
            select(func.count(Service.id)).where(Service.workspace_id == workspace_id)
        )
    ).scalar_one()
    open_incident_count = (
        await session.execute(
            select(func.count(Incident.id)).where(
                Incident.workspace_id == workspace_id,
                Incident.status == "open",
            )
        )
    ).scalar_one()
    total_incident_count = (
        await session.execute(
            select(func.count(Incident.id)).where(Incident.workspace_id == workspace_id)
        )
    ).scalar_one()
    agent_run_count = (
        await session.execute(
            select(func.count(AgentRun.id)).where(AgentRun.workspace_id == workspace_id)
        )
    ).scalar_one()

    return DashboardSummaryOut(
        workspace_id=workspace_id,
        project_count=int(project_count or 0),
        service_count=int(service_count or 0),
        open_incident_count=int(open_incident_count or 0),
        total_incident_count=int(total_incident_count or 0),
        agent_run_count=int(agent_run_count or 0),
    )
