"""Async SQLAlchemy engine and bounded connection pool for sandbox-postgres."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import get_orders_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_sandbox_engine() -> AsyncEngine:
    """Return or lazily create the bounded sandbox async engine."""
    global _engine
    if _engine is None:
        settings = get_orders_settings()
        kwargs: dict[str, object] = {
            "pool_pre_ping": True,
            "future": True,
        }
        if not settings.sandbox_database_url.startswith("sqlite"):
            kwargs.update(
                {
                    "pool_size": settings.db_pool_size,
                    "max_overflow": settings.db_max_overflow,
                    "pool_timeout": settings.db_pool_timeout_seconds,
                }
            )
        _engine = create_async_engine(settings.sandbox_database_url, **kwargs)
    return _engine


def get_sandbox_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return or lazily create the sandbox session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_sandbox_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_sandbox_db() -> AsyncIterator[AsyncSession]:
    """Yield a transactional sandbox database session."""
    factory = get_sandbox_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
