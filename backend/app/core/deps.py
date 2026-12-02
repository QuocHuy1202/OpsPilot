"""FastAPI dependency injection for authentication and workspace-scoped RBAC."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

import jwt
from fastapi import Depends, Path
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.models import User, WorkspaceMember
from app.db.session import get_db_session

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> User:
    """Authenticate Bearer JWT and load active user."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing Bearer access token")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload.get("sub", "")))
    except (jwt.PyJWTError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired access token") from exc

    result = await session.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("Authenticated user not found or inactive")
    return user


async def get_workspace_membership(
    workspace_id: Annotated[UUID, Path(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceMember:
    """Verify the authenticated user belongs to the requested workspace."""
    stmt = (
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.role), selectinload(WorkspaceMember.user))
        .where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == current_user.id,
        )
    )
    member = (await session.execute(stmt)).scalar_one_or_none()
    if member is None:
        raise ForbiddenError("User does not have access to this workspace")
    return member


def require_workspace_role(
    *allowed_roles: str,
) -> Callable[..., Coroutine[Any, Any, WorkspaceMember]]:
    """Dependency factory enforcing RBAC role membership within a workspace."""

    async def _check_role(
        member: Annotated[WorkspaceMember, Depends(get_workspace_membership)],
    ) -> WorkspaceMember:
        if member.role.name not in allowed_roles:
            raise ForbiddenError(f"Role '{member.role.name}' is not permitted for this operation")
        return member

    return _check_role
