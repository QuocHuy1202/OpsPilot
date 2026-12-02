"""Bounded multi-turn context builder for OpsPilot Conversational Assistant."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ConversationMessageRecord,
    ConversationRecord,
    MemoryRecordDB,
)


async def build_bounded_context(
    session: AsyncSession,
    *,
    conversation: ConversationRecord,
    recent_limit: int = 8,
) -> dict[str, Any]:
    """Assemble bounded conversation turns + separate verified operational memory."""
    recent_rows = (
        (
            await session.execute(
                select(ConversationMessageRecord)
                .where(ConversationMessageRecord.conversation_id == conversation.id)
                .order_by(ConversationMessageRecord.created_at.desc())
                .limit(recent_limit)
            )
        )
        .scalars()
        .all()
    )
    recent_turns = [
        {
            "role": m.role,
            "content": m.content[:600],
            "created_at": m.created_at.isoformat(),
        }
        for m in reversed(recent_rows)
    ]

    mem_stmt = select(MemoryRecordDB).where(
        MemoryRecordDB.workspace_id == conversation.workspace_id,
        MemoryRecordDB.status == "ACTIVE",
    )
    if conversation.service_name:
        mem_stmt = mem_stmt.where(MemoryRecordDB.service_name == conversation.service_name)
    mem_rows = (
        (await session.execute(mem_stmt.order_by(MemoryRecordDB.last_validated_at.desc()).limit(3)))
        .scalars()
        .all()
    )

    return {
        "conversation_id": str(conversation.id),
        "workspace_id": str(conversation.workspace_id),
        "project_id": str(conversation.project_id) if conversation.project_id else None,
        "service_name": conversation.service_name,
        "active_investigation_id": (
            str(conversation.active_investigation_id)
            if conversation.active_investigation_id
            else None
        ),
        "conversation_summary": conversation.summary[:500],
        "recent_turns": recent_turns,
        "verified_operational_memory": [
            {
                "memory_id": mr.memory_id,
                "memory_type": mr.memory_type,
                "title": mr.title,
                "root_cause_summary": mr.root_cause_summary,
                "service_name": mr.service_name,
            }
            for mr in mem_rows
        ],
    }


async def load_authorized_investigation_id(
    conversation: ConversationRecord,
) -> UUID | None:
    """Return active investigation UUID bound to conversation if present."""
    return conversation.active_investigation_id
