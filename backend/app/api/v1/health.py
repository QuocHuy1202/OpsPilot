"""Health and readiness endpoints (/health, /health/live, /ready, /health/ready)."""

import asyncio
from typing import Annotated

import redis.asyncio as aioredis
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
    redis: str = "unchecked"


@router.get("/health", response_model=HealthResponse)
@router.get("/health/live", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    """Return process liveness."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="opspilot-api",
        environment=settings.app_env,
    )


@router.get("/ready", response_model=ReadinessResponse)
@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ReadinessResponse | JSONResponse:
    """Verify required database and Redis connectivity before accepting traffic."""
    settings = get_settings()
    db_status = "ok"
    redis_status = "ok"

    try:
        await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)
    except Exception:  # noqa: BLE001
        db_status = "unavailable"

    try:
        client = aioredis.from_url(settings.redis_url, socket_timeout=2.0)  # type: ignore[no-untyped-call]
        await asyncio.wait_for(client.ping(), timeout=2.0)
        await client.aclose()
    except Exception:  # noqa: BLE001
        redis_status = "unavailable"

    if db_status != "ok" or (
        settings.app_env in ("staging", "production") and redis_status != "ok"
    ):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ReadinessResponse(
                status="not_ready", database=db_status, redis=redis_status
            ).model_dump(),
        )
    return ReadinessResponse(status="ready", database=db_status, redis=redis_status)
