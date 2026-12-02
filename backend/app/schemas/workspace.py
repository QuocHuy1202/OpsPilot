"""Workspace, project, and service schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class WorkspaceOut(BaseModel):
    """Workspace response schema."""

    id: UUID
    organization_id: UUID
    name: str
    slug: str
    role: str
    created_at: datetime


class ProjectCreate(BaseModel):
    """Create project request."""

    name: str = Field(min_length=2, max_length=128)
    description: str = Field(default="", max_length=2000)


class ProjectOut(BaseModel):
    """Project response schema."""

    id: UUID
    workspace_id: UUID
    owner_id: UUID
    name: str
    description: str
    created_at: datetime


class ServiceCreate(BaseModel):
    """Create service request."""

    project_id: UUID
    name: str = Field(min_length=2, max_length=128)
    environment: str = Field(default="sandbox", max_length=32)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class ServiceOut(BaseModel):
    """Service response schema."""

    id: UUID
    workspace_id: UUID
    project_id: UUID
    name: str
    environment: str
    metadata_json: dict[str, Any]
    created_at: datetime
