"""Incident and dashboard summary schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class IncidentCreate(BaseModel):
    """Create manual incident request."""

    project_id: UUID
    service_id: UUID | None = None
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(default="", max_length=5000)
    fingerprint: str = Field(default="", max_length=128)


class IncidentOut(BaseModel):
    """Incident response schema."""

    id: UUID
    workspace_id: UUID
    project_id: UUID
    service_id: UUID | None
    fingerprint: str
    severity: str
    status: str
    title: str
    description: str
    opened_at: datetime
    closed_at: datetime | None


class DashboardSummaryOut(BaseModel):
    """Real database-backed workspace summary (never fabricated)."""

    workspace_id: UUID
    project_count: int
    service_count: int
    open_incident_count: int
    total_incident_count: int
    agent_run_count: int
