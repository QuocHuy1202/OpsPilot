"""Typed Pydantic contracts for External Project Integration."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ConnectionType = Literal[
    "local_directory",
    "local_git",
    "remote_git_unsupported",
    "docker_app",
    "http_service",
]


class RegisterExternalProjectRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    connection_type: ConnectionType = "local_directory"
    root_path: str = Field(..., min_length=1, max_length=512)
    read_only: bool = True
    consent_granted: bool = False
    telemetry_config: dict[str, Any] = Field(default_factory=dict)


class SyncExternalProjectPayload(BaseModel):
    detected_stack: dict[str, Any] = Field(default_factory=dict)
    git_summary: dict[str, Any] = Field(default_factory=dict)
    files: list[dict[str, Any]] = Field(default_factory=list)


class ConnectorHeartbeatRequest(BaseModel):
    holder_id: str = Field(..., min_length=1, max_length=128)
    host_os: str = Field(default="windows", max_length=64)
    allowed_roots: list[str] = Field(default_factory=list)


class ExternalProjectResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    connection_type: str
    root_path: str
    status: str
    read_only: bool
    consent_granted: bool
    detected_stack: dict[str, Any]
    git_summary: dict[str, Any]
    telemetry_config: dict[str, Any]
    last_synced_at: datetime | None
    created_at: datetime


class ProjectConnectorSessionResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    holder_id: str
    host_os: str
    status: str
    allowed_roots: list[str]
    last_heartbeat_at: datetime
