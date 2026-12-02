"""Shared pytest fixtures for async API and database integration tests."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Organization, Role, User, Workspace, WorkspaceMember
from app.db.session import get_db_session
from app.main import create_app


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Provide an isolated in-memory SQLite async session per test."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def seeded_client(
    db_session: AsyncSession,
) -> AsyncIterator[tuple[AsyncClient, dict[str, str]]]:
    """Provide an AsyncClient wired to a seeded test database."""
    roles = {}
    for name in ("viewer", "investigator", "approver", "admin"):
        role = Role(name=name, description=f"{name} role")
        db_session.add(role)
        await db_session.flush()
        roles[name] = role

    org = Organization(name="Test Org", slug="test-org")
    db_session.add(org)
    await db_session.flush()

    ws_primary = Workspace(organization_id=org.id, name="Primary WS", slug="primary-ws")
    ws_other = Workspace(organization_id=org.id, name="Isolated WS", slug="isolated-ws")
    db_session.add_all([ws_primary, ws_other])
    await db_session.flush()

    investigator = User(
        email="investigator@test.local",
        full_name="Test Investigator",
        password_hash=hash_password("TestInvestigatorPass123!"),
        is_active=True,
    )
    approver = User(
        email="approver@test.local",
        full_name="Test Approver",
        password_hash=hash_password("TestApproverPass123!"),
        is_active=True,
    )
    db_session.add_all([investigator, approver])
    await db_session.flush()

    db_session.add_all(
        [
            WorkspaceMember(
                workspace_id=ws_primary.id,
                user_id=investigator.id,
                role_id=roles["investigator"].id,
            ),
            WorkspaceMember(
                workspace_id=ws_primary.id,
                user_id=approver.id,
                role_id=roles["approver"].id,
            ),
        ]
    )
    await db_session.commit()

    app = create_app()

    async def _override_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield (
            client,
            {
                "primary_ws_id": str(ws_primary.id),
                "other_ws_id": str(ws_other.id),
                "investigator_email": investigator.email,
                "investigator_password": "TestInvestigatorPass123!",
                "approver_email": approver.email,
                "approver_password": "TestApproverPass123!",
                "random_id": str(uuid4()),
            },
        )
