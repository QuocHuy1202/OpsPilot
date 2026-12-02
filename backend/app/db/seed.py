"""Development-only database seeding for roles, demo workspace, and test accounts."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Organization, Project, Role, Service, User, Workspace, WorkspaceMember
from app.db.session import get_session_factory

DEFAULT_ROLES = [
    ("viewer", "Read-only access to workspace resources"),
    ("investigator", "Can create incidents and run read-only investigations"),
    ("approver", "Can approve or reject remediation plans"),
    ("admin", "Full workspace administration"),
]


async def seed_development_data(session: AsyncSession) -> None:
    """Idempotently seed roles, dev organization/workspace, and investigator/approver users."""
    settings = get_settings()
    if settings.app_env not in ("development", "test"):
        raise RuntimeError("Development seeding is forbidden outside development/test environments")

    if not settings.dev_seed_investigator_password or not settings.dev_seed_approver_password:
        raise RuntimeError(
            "DEV_SEED_INVESTIGATOR_PASSWORD and DEV_SEED_APPROVER_PASSWORD must be set for seeding"
        )

    roles_by_name: dict[str, Role] = {}
    for role_name, desc in DEFAULT_ROLES:
        role = (
            await session.execute(select(Role).where(Role.name == role_name))
        ).scalar_one_or_none()
        if role is None:
            role = Role(name=role_name, description=desc)
            session.add(role)
            await session.flush()
        roles_by_name[role_name] = role

    org = (
        await session.execute(select(Organization).where(Organization.slug == "opspilot-demo"))
    ).scalar_one_or_none()
    if org is None:
        org = Organization(name="OpsPilot Demo Org", slug="opspilot-demo")
        session.add(org)
        await session.flush()

    workspace = (
        await session.execute(
            select(Workspace).where(
                Workspace.organization_id == org.id,
                Workspace.slug == "demo-sandbox",
            )
        )
    ).scalar_one_or_none()
    if workspace is None:
        workspace = Workspace(organization_id=org.id, name="Demo Sandbox", slug="demo-sandbox")
        session.add(workspace)
        await session.flush()

    async def ensure_user(email: str, full_name: str, password: str, role_name: str) -> User:
        user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                is_active=True,
            )
            session.add(user)
            await session.flush()

        member = (
            await session.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace.id,
                    WorkspaceMember.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            session.add(
                WorkspaceMember(
                    workspace_id=workspace.id,
                    user_id=user.id,
                    role_id=roles_by_name[role_name].id,
                )
            )
            await session.flush()
        return user

    investigator = await ensure_user(
        settings.dev_seed_investigator_email,
        "Dev Investigator",
        settings.dev_seed_investigator_password,
        "investigator",
    )
    await ensure_user(
        settings.dev_seed_approver_email,
        "Dev Approver",
        settings.dev_seed_approver_password,
        "approver",
    )

    project = (
        await session.execute(
            select(Project).where(
                Project.workspace_id == workspace.id,
                Project.name == "orders-platform",
            )
        )
    ).scalar_one_or_none()
    if project is None:
        project = Project(
            workspace_id=workspace.id,
            owner_id=investigator.id,
            name="orders-platform",
            description="Synthetic demo platform for incident investigation",
        )
        session.add(project)
        await session.flush()

    service = (
        await session.execute(
            select(Service).where(
                Service.project_id == project.id,
                Service.name == "orders-api-sandbox",
            )
        )
    ).scalar_one_or_none()
    if service is None:
        session.add(
            Service(
                workspace_id=workspace.id,
                project_id=project.id,
                name="orders-api-sandbox",
                environment="sandbox",
                metadata_json={"synthetic": True},
            )
        )

    await session.commit()


async def _main() -> None:
    factory = get_session_factory()
    async with factory() as session:
        await seed_development_data(session)


if __name__ == "__main__":
    asyncio.run(_main())
