"""Health and readiness endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db_session

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response schema."""

    status: str
    service: str
    environment: str


class ReadinessResponse(BaseModel):
    """Readiness response schema."""

    status: str
    database: str


@router.get("/health", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    """Return process liveness."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="opspilot-api",
        environment=settings.app_env,
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ReadinessResponse | JSONResponse:
    """Verify database connectivity before accepting traffic."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ReadinessResponse(status="not_ready", database="unavailable").model_dump(),
        )
    return ReadinessResponse(status="ready", database="ok")
