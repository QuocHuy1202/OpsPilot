"""Authentication and user profile schemas."""

from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Email and password login request."""

    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)


class WorkspaceRoleSummary(BaseModel):
    """Workspace membership and RBAC role summary."""

    workspace_id: UUID
    workspace_name: str
    workspace_slug: str
    role: str


class UserProfile(BaseModel):
    """Authenticated user profile without sensitive fields."""

    id: UUID
    email: str
    full_name: str
    workspaces: list[WorkspaceRoleSummary]


class TokenResponse(BaseModel):
    """JWT Bearer token response."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in_minutes: int
    user: UserProfile
