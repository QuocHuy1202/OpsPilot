"""Ordered, sanitized investigation event persistence for SSE streaming."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.redaction import redact_dict
from app.db.models import InvestigationEvent


class InvestigationEventEmitter:
    """Persists sanitized investigation events with monotonic sequence numbers."""

    def __init__(
        self,
        *,
        investigation_id: UUID,
        workspace_id: UUID,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._investigation_id = investigation_id
        self._workspace_id = workspace_id
        self._session_factory = session_factory
        self._sequence = 0

    async def initialize_sequence(self) -> None:
        """Load current max sequence so resumed runs continue monotonically."""
        async with self._session_factory() as session:
            max_seq = (
                await session.execute(
                    select(func.max(InvestigationEvent.sequence)).where(
                        InvestigationEvent.investigation_id == self._investigation_id
                    )
                )
            ).scalar_one()
            self._sequence = int(max_seq or 0)

    async def emit(self, event_type: str, payload: dict[str, Any]) -> None:
        """Persist a single redacted event."""
        self._sequence += 1
        seq = self._sequence
        safe_payload = redact_dict(payload)
        async with self._session_factory() as session:
            session.add(
                InvestigationEvent(
                    investigation_id=self._investigation_id,
                    workspace_id=self._workspace_id,
                    sequence=seq,
                    event_type=event_type,
                    payload=safe_payload,
                )
            )
            await session.commit()
