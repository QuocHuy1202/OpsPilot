"""Workspace, project, and service management."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError
from app.db.models import Project, Service, Workspace, WorkspaceMember
from app.schemas.workspace import ProjectCreate, ProjectOut, ServiceCreate, ServiceOut, WorkspaceOut


async def list_user_workspaces(session: AsyncSession, user_id: UUID) -> list[WorkspaceOut]:
    """List workspaces the user is a member of."""
    stmt = (
        select(Workspace, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .options(selectinload(WorkspaceMember.role))
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.desc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        WorkspaceOut(
            id=ws.id,
            organization_id=ws.organization_id,
            name=ws.name,
            slug=ws.slug,
            role=member.role.name,
            created_at=ws.created_at,
        )
        for ws, member in rows
    ]


async def list_projects(session: AsyncSession, workspace_id: UUID) -> list[ProjectOut]:
    """List projects scoped to a workspace."""
    stmt = (
        select(Project)
        .where(Project.workspace_id == workspace_id)
        .order_by(Project.created_at.desc())
    )
    projects = (await session.execute(stmt)).scalars().all()
    return [
        ProjectOut(
            id=p.id,
            workspace_id=p.workspace_id,
            owner_id=p.owner_id,
            name=p.name,
            description=p.description,
            created_at=p.created_at,
        )
        for p in projects
    ]


async def create_project(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    owner_id: UUID,
    payload: ProjectCreate,
) -> ProjectOut:
    """Create a project inside the authorized workspace."""
    project = Project(
        workspace_id=workspace_id,
        owner_id=owner_id,
        name=payload.name,
        description=payload.description,
    )
    session.add(project)
    await session.flush()
    return ProjectOut(
        id=project.id,
        workspace_id=project.workspace_id,
        owner_id=project.owner_id,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
    )


async def list_services(session: AsyncSession, workspace_id: UUID) -> list[ServiceOut]:
    """List services scoped to a workspace."""
    stmt = (
        select(Service)
        .where(Service.workspace_id == workspace_id)
        .order_by(Service.created_at.desc())
    )
    services = (await session.execute(stmt)).scalars().all()
    return [
        ServiceOut(
            id=s.id,
            workspace_id=s.workspace_id,
            project_id=s.project_id,
            name=s.name,
            environment=s.environment,
            metadata_json=s.metadata_json,
            created_at=s.created_at,
        )
        for s in services
    ]


async def create_service(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    payload: ServiceCreate,
) -> ServiceOut:
    """Create a service inside a project belonging to the authorized workspace."""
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

    service = Service(
        workspace_id=workspace_id,
        project_id=project.id,
        name=payload.name,
        environment=payload.environment,
        metadata_json=payload.metadata_json,
    )
    session.add(service)
    await session.flush()
    return ServiceOut(
        id=service.id,
        workspace_id=service.workspace_id,
        project_id=service.project_id,
        name=service.name,
        environment=service.environment,
        metadata_json=service.metadata_json,
        created_at=service.created_at,
    )
