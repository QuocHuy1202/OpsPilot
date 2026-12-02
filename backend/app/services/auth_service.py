"""Authentication and RBAC membership service."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, verify_password
from app.db.models import User, Workspace, WorkspaceMember
from app.schemas.auth import TokenResponse, UserProfile, WorkspaceRoleSummary


async def get_user_profile(session: AsyncSession, user: User) -> UserProfile:
    """Load user profile with workspace memberships and RBAC roles."""
    stmt = (
        select(WorkspaceMember, Workspace)
        .join(Workspace, Workspace.id == WorkspaceMember.workspace_id)
        .options(selectinload(WorkspaceMember.role))
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.name)
    )
    rows = (await session.execute(stmt)).all()
    workspaces = [
        WorkspaceRoleSummary(
            workspace_id=ws.id,
            workspace_name=ws.name,
            workspace_slug=ws.slug,
            role=member.role.name,
        )
        for member, ws in rows
    ]
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        workspaces=workspaces,
    )


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> TokenResponse:
    """Verify credentials and issue a signed JWT access token."""
    user = (
        await session.execute(select(User).where(User.email == email, User.is_active.is_(True)))
    ).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")

    settings = get_settings()
    token = create_access_token(subject=user.id, email=user.email)
    profile = await get_user_profile(session, user)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.jwt_expire_minutes,
        user=profile,
    )
