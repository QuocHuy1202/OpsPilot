"""Persistent LangGraph checkpointer backed by PostgreSQL (with MemorySaver test fallback)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from app.core.config import get_settings


def _psycopg_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )


@asynccontextmanager
async def open_checkpointer(*, database_url: str | None = None) -> AsyncIterator[Any]:
    """Open an AsyncPostgresSaver for Postgres DSNs or MemorySaver for SQLite tests."""
    dsn = database_url or get_settings().database_url
    if dsn.startswith("sqlite"):
        yield MemorySaver()
        return

    pg_dsn = _psycopg_dsn(dsn)
    async with AsyncConnectionPool(
        conninfo=pg_dsn,
        max_size=5,
        kwargs={"autocommit": True, "prepare_threshold": 0},
    ) as pool:
        saver = AsyncPostgresSaver(pool)  # type: ignore[arg-type]
        await saver.setup()
        yield saver
