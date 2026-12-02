"""Persistent deduplicated notification service for OpsPilot Phase 13."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models import NotificationRecord
from app.notifications.contracts import NotificationListResponse, NotificationResponse


def to_notification_out(row: NotificationRecord) -> NotificationResponse:
    return NotificationResponse(
        id=row.id,
        workspace_id=row.workspace_id,
        user_id=row.user_id,
        category=row.category,
        severity=row.severity,
        title=row.title,
        message=row.message,
        resource_type=row.resource_type,
        resource_id=row.resource_id,
        deep_link=row.deep_link,
        read_at=row.read_at,
        created_at=row.created_at,
    )


async def create_notification(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    category: str,
    severity: str,
    title: str,
    message: str,
    user_id: UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    deep_link: str | None = None,
    dedup_key: str | None = None,
) -> NotificationRecord:
    """Persist an in-app notification with optional unread deduplication."""
    if dedup_key:
        existing = (
            await session.execute(
                select(NotificationRecord).where(
                    NotificationRecord.workspace_id == workspace_id,
                    NotificationRecord.dedup_key == dedup_key,
                    NotificationRecord.read_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.message = message
            return existing

    row = NotificationRecord(
        workspace_id=workspace_id,
        user_id=user_id,
        category=category,
        severity=severity,
        title=title[:200],
        message=message,
        resource_type=resource_type,
        resource_id=resource_id,
        deep_link=deep_link,
        dedup_key=dedup_key,
    )
    session.add(row)
    await session.flush()
    return row


async def list_notifications(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    limit: int = 30,
) -> NotificationListResponse:
    rows = (
        (
            await session.execute(
                select(NotificationRecord)
                .where(NotificationRecord.workspace_id == workspace_id)
                .order_by(NotificationRecord.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    unread = (
        await session.execute(
            select(func.count(NotificationRecord.id)).where(
                NotificationRecord.workspace_id == workspace_id,
                NotificationRecord.read_at.is_(None),
            )
        )
    ).scalar_one()
    return NotificationListResponse(
        items=[to_notification_out(r) for r in rows],
        unread_count=int(unread or 0),
    )


async def mark_notification_read(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    notification_id: UUID,
) -> NotificationResponse:
    row = (
        await session.execute(
            select(NotificationRecord).where(
                NotificationRecord.id == notification_id,
                NotificationRecord.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(row)
    return to_notification_out(row)
