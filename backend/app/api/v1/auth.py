"""Authentication endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.models import User
from app.db.session import get_db_session
from app.schemas.auth import LoginRequest, TokenResponse, UserProfile
from app.services.auth_service import authenticate_user, get_user_profile

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TokenResponse:
    """Authenticate user with email/password and return Bearer JWT."""
    return await authenticate_user(session, email=payload.email, password=payload.password)


@router.get("/me", response_model=UserProfile)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserProfile:
    """Return the authenticated user's profile and workspace roles."""
    return await get_user_profile(session, current_user)
