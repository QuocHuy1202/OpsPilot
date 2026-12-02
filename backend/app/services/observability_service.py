"""Application-level PostgreSQL telemetry and audit persistence."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import redact_dict
from app.db.models import AgentRun, AgentStep, AuditLog, ToolCall


async def record_agent_run(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    incident_id: UUID,
    initiated_by: UUID,
    model: str,
    trace_id: str,
    status: str = "pending",
) -> AgentRun:
    """Persist an agent execution record in PostgreSQL."""
    run = AgentRun(
        workspace_id=workspace_id,
        incident_id=incident_id,
        initiated_by=initiated_by,
        model=model,
        trace_id=trace_id,
        status=status,
    )
    session.add(run)
    await session.flush()
    return run


async def record_agent_step(
    session: AsyncSession,
    *,
    run_id: UUID,
    sequence: int,
    node: str,
    status: str,
    summary: str,
) -> AgentStep:
    """Persist a single agent graph node step."""
    step = AgentStep(
        run_id=run_id,
        sequence=sequence,
        node=node,
        status=status,
        summary=summary,
    )
    session.add(step)
    await session.flush()
    return step


async def record_tool_call(
    session: AsyncSession,
    *,
    run_id: UUID,
    tool_name: str,
    args: dict[str, Any],
    status: str,
    duration_ms: int,
) -> ToolCall:
    """Persist a redacted tool invocation record."""
    call = ToolCall(
        run_id=run_id,
        tool_name=tool_name,
        args_redacted=redact_dict(args),
        status=status,
        duration_ms=duration_ms,
    )
    session.add(call)
    await session.flush()
    return call


async def record_audit_log(
    session: AsyncSession,
    *,
    workspace_id: UUID | None,
    actor_id: UUID | None,
    action: str,
    target_type: str,
    target_id: str,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an immutable redacted audit log entry."""
    entry = AuditLog(
        workspace_id=workspace_id,
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata_json=redact_dict(metadata or {}),
    )
    session.add(entry)
    await session.flush()
    return entry
