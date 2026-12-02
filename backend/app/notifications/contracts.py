"""Contracts for Phase 13 Notification Center."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class NotificationResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    user_id: UUID | None
    category: str
    severity: str
    title: str
    message: str
    resource_type: str | None
    resource_id: str | None
    deep_link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    unread_count: int
