"""Workspace-scoped REST API for tool discovery, execution, and execution history."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.models import ToolCall, WorkspaceMember
from app.db.session import get_db_session
from app.observability.otel import get_current_trace_id
from app.tools.catalog import get_tool_gateway, get_tool_registry
from app.tools.contracts import ExecutionContext, ToolCategory, ToolResultEnvelope
from app.tools.registry import UnknownToolError

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["tools"])


class ToolCatalogItemOut(BaseModel):
    """Tool metadata and JSON Schema for REST discovery."""

    name: str
    version: str
    description: str
    category: str
    risk_class: str
    side_effect_class: str
    required_permissions: list[str]
    timeout_seconds: float
    max_output_bytes: int
    supported_scopes: list[str]
    enabled: bool
    input_schema: dict[str, Any]


class ToolExecuteIn(BaseModel):
    """Manual tool execution payload."""

    arguments: dict[str, Any] = Field(default_factory=dict)
    project_id: UUID | None = None
    service_id: UUID | None = None
    incident_id: UUID | None = None


class ToolCallHistoryOut(BaseModel):
    """Persisted tool execution record."""

    id: UUID
    workspace_id: UUID | None
    project_id: UUID | None
    service_id: UUID | None
    incident_id: UUID | None
    caller_id: UUID | None
    tool_name: str
    tool_version: str
    execution_source: str
    args_redacted: dict[str, Any]
    output_summary: dict[str, Any]
    status: str
    error_code: str | None
    error_message: str | None
    evidence_refs: list[str]
    retry_count: int
    truncated: bool
    request_id: str
    trace_id: str
    duration_ms: int
    started_at: datetime
    completed_at: datetime | None


@router.get("/tools", response_model=list[ToolCatalogItemOut])
async def list_tools(
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    category: Annotated[ToolCategory | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=64)] = None,
) -> list[ToolCatalogItemOut]:
    """Discover tools permitted for the caller's workspace role."""
    registry = get_tool_registry()
    tools = registry.list_tools(category=category, role=member.role.name)
    if search:
        q = search.lower()
        tools = [t for t in tools if q in t.name.lower() or q in t.description.lower()]
    return [ToolCatalogItemOut(**registry.to_catalog_dict(t)) for t in tools]


@router.get("/tools/{tool_name}", response_model=ToolCatalogItemOut)
async def get_tool_detail(
    tool_name: str,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
) -> ToolCatalogItemOut:
    """Retrieve metadata and JSON Schema for a single registered tool."""
    registry = get_tool_registry()
    try:
        tool = registry.resolve(tool_name)
    except UnknownToolError as exc:
        raise NotFoundError(f"Tool '{tool_name}' not found") from exc

    if member.role.name not in tool.required_permissions:
        raise NotFoundError(f"Tool '{tool_name}' not available for role '{member.role.name}'")
    return ToolCatalogItemOut(**registry.to_catalog_dict(tool))


@router.post("/tools/{tool_name}/execute", response_model=ToolResultEnvelope)
async def execute_tool(
    workspace_id: UUID,
    tool_name: str,
    payload: ToolExecuteIn,
    request: Request,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ToolResultEnvelope:
    """Execute a registered investigation tool through ToolExecutionGateway."""
    context = ExecutionContext(
        user_id=member.user_id,
        workspace_id=workspace_id,
        role=member.role.name,
        project_id=payload.project_id,
        service_id=payload.service_id,
        incident_id=payload.incident_id,
        request_id=getattr(request.state, "request_id", str(uuid4())),
        trace_id=get_current_trace_id(),
        execution_source="rest",
    )
    gateway = get_tool_gateway()
    return await gateway.execute(
        tool_name=tool_name,
        raw_args=payload.arguments,
        context=context,
        session=session,
    )


@router.get("/tool-calls", response_model=list[ToolCallHistoryOut])
async def list_tool_calls(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    tool_name: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ToolCallHistoryOut]:
    """List recent persisted tool executions scoped to the workspace."""
    stmt = select(ToolCall).where(ToolCall.workspace_id == workspace_id)
    if tool_name:
        stmt = stmt.where(ToolCall.tool_name == tool_name)
    stmt = stmt.order_by(ToolCall.created_at.desc()).limit(limit).offset(offset)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        ToolCallHistoryOut(
            id=r.id,
            workspace_id=r.workspace_id,
            project_id=r.project_id,
            service_id=r.service_id,
            incident_id=r.incident_id,
            caller_id=r.caller_id,
            tool_name=r.tool_name,
            tool_version=r.tool_version,
            execution_source=r.execution_source,
            args_redacted=r.args_redacted,
            output_summary=r.output_summary,
            status=r.status,
            error_code=r.error_code,
            error_message=r.error_message,
            evidence_refs=r.evidence_refs,
            retry_count=r.retry_count,
            truncated=r.truncated,
            request_id=r.request_id,
            trace_id=r.trace_id,
            duration_ms=r.duration_ms,
            started_at=r.started_at,
            completed_at=r.completed_at,
        )
        for r in rows
    ]


@router.get("/tool-calls/{tool_call_id}", response_model=ToolCallHistoryOut)
async def get_tool_call_detail(
    workspace_id: UUID,
    tool_call_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ToolCallHistoryOut:
    """Retrieve a single persisted tool execution record."""
    row = (
        await session.execute(
            select(ToolCall).where(
                ToolCall.id == tool_call_id,
                ToolCall.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Tool call record not found")

    return ToolCallHistoryOut(
        id=row.id,
        workspace_id=row.workspace_id,
        project_id=row.project_id,
        service_id=row.service_id,
        incident_id=row.incident_id,
        caller_id=row.caller_id,
        tool_name=row.tool_name,
        tool_version=row.tool_version,
        execution_source=row.execution_source,
        args_redacted=row.args_redacted,
        output_summary=row.output_summary,
        status=row.status,
        error_code=row.error_code,
        error_message=row.error_message,
        evidence_refs=row.evidence_refs,
        retry_count=row.retry_count,
        truncated=row.truncated,
        request_id=row.request_id,
        trace_id=row.trace_id,
        duration_ms=row.duration_ms,
        started_at=row.started_at,
        completed_at=row.completed_at,
    )
