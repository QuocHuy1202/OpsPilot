"""Authenticated MCP task orchestration tools for Antigravity & Codex runtimes."""

import json
from typing import Any
from uuid import UUID

import mcp.types as types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.external_tasks.service import (
    claim_external_task,
    get_external_task_context,
    list_pending_external_tasks,
    report_external_task_failure,
    submit_external_task_result,
)
from app.agent.runtime.contracts import AgentTaskResult
from app.core.redaction import redact_text
from app.db.models import Incident, Investigation, InvestigationTaskRecord
from app.tools.contracts import ExecutionContext

TASK_TOOL_NAMES = {
    "get_investigation_context",
    "list_pending_agent_tasks",
    "claim_agent_task",
    "get_agent_task_context",
    "submit_agent_task_result",
    "report_agent_task_failure",
    "request_additional_evidence",
    "get_investigation_evidence",
    "get_investigation_status",
}


def list_task_mcp_tools(role: str) -> list[types.Tool]:
    """Return task-orchestration MCP tools authorized for the caller's workspace role."""
    if role not in ("investigator", "approver", "admin"):
        return []
    return [
        types.Tool(
            name="get_investigation_context",
            description="Get symptom-only investigation context (never ground truth).",
            inputSchema={
                "type": "object",
                "properties": {"investigation_id": {"type": "string"}},
                "required": ["investigation_id"],
            },
        ),
        types.Tool(
            name="list_pending_agent_tasks",
            description="List pending external agent tasks in the active workspace.",
            inputSchema={
                "type": "object",
                "properties": {"investigation_id": {"type": "string"}},
            },
        ),
        types.Tool(
            name="claim_agent_task",
            description="Atomically claim a pending external agent task with a bounded lease.",
            inputSchema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "holder_id": {"type": "string"},
                    "lease_seconds": {"type": "integer", "default": 180},
                },
                "required": ["task_id", "holder_id"],
            },
        ),
        types.Tool(
            name="get_agent_task_context",
            description="Get bounded role objective, allowed tools, and symptoms for a task.",
            inputSchema={
                "type": "object",
                "properties": {"task_id": {"type": "string"}},
                "required": ["task_id"],
            },
        ),
        types.Tool(
            name="submit_agent_task_result",
            description="Submit validated structured findings and verified evidence_refs for a leased task.",
            inputSchema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "holder_id": {"type": "string"},
                    "result": {"type": "object"},
                },
                "required": ["task_id", "holder_id", "result"],
            },
        ),
        types.Tool(
            name="report_agent_task_failure",
            description="Report a structured failure on a claimed external agent task.",
            inputSchema={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                    "holder_id": {"type": "string"},
                    "error_code": {"type": "string"},
                    "message": {"type": "string"},
                },
                "required": ["task_id", "holder_id", "error_code", "message"],
            },
        ),
        types.Tool(
            name="request_additional_evidence",
            description="Request Supervisor follow-up evidence collection for an investigation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "investigation_id": {"type": "string"},
                    "objective": {"type": "string"},
                },
                "required": ["investigation_id", "objective"],
            },
        ),
        types.Tool(
            name="get_investigation_evidence",
            description="List verified evidence references collected for an investigation.",
            inputSchema={
                "type": "object",
                "properties": {"investigation_id": {"type": "string"}},
                "required": ["investigation_id"],
            },
        ),
        types.Tool(
            name="get_investigation_status",
            description="Get current investigation lifecycle status and execution mode.",
            inputSchema={
                "type": "object",
                "properties": {"investigation_id": {"type": "string"}},
                "required": ["investigation_id"],
            },
        ),
    ]


async def call_task_mcp_tool(
    *,
    name: str,
    arguments: dict[str, Any],
    context: ExecutionContext,
    session: AsyncSession,
) -> tuple[bool, str]:
    """Execute a task-orchestration MCP tool under workspace RBAC. Returns (is_error, json_text)."""
    if context.role not in ("investigator", "approver", "admin"):
        return True, json.dumps(
            {"error": "FORBIDDEN", "message": "Role not authorized for task tools"}
        )

    try:
        if name == "list_pending_agent_tasks":
            inv_id = (
                UUID(arguments["investigation_id"]) if arguments.get("investigation_id") else None
            )
            pending_items = await list_pending_external_tasks(session, context.workspace_id, inv_id)
            return False, json.dumps(pending_items, default=str)

        if name == "claim_agent_task":
            res = await claim_external_task(
                session,
                workspace_id=context.workspace_id,
                task_id=str(arguments["task_id"]),
                holder_id=str(arguments["holder_id"]),
                actor_id=context.user_id,
                lease_seconds=int(arguments.get("lease_seconds", 180)),
            )
            return False, json.dumps(res, default=str)

        if name == "get_agent_task_context":
            res = await get_external_task_context(
                session,
                workspace_id=context.workspace_id,
                task_id=str(arguments["task_id"]),
            )
            return False, json.dumps(res, default=str)

        if name == "submit_agent_task_result":
            parsed = AgentTaskResult.model_validate(arguments["result"])
            res = await submit_external_task_result(
                session,
                workspace_id=context.workspace_id,
                task_id=str(arguments["task_id"]),
                holder_id=str(arguments["holder_id"]),
                actor_id=context.user_id,
                result=parsed,
            )
            return False, json.dumps(res, default=str)

        if name == "report_agent_task_failure":
            res = await report_external_task_failure(
                session,
                workspace_id=context.workspace_id,
                task_id=str(arguments["task_id"]),
                holder_id=str(arguments["holder_id"]),
                actor_id=context.user_id,
                error_code=str(arguments["error_code"]),
                message=str(arguments["message"]),
            )
            return False, json.dumps(res, default=str)

        inv_uuid = UUID(str(arguments["investigation_id"]))
        inv = (
            await session.execute(
                select(Investigation).where(
                    Investigation.id == inv_uuid,
                    Investigation.workspace_id == context.workspace_id,
                )
            )
        ).scalar_one_or_none()
        if inv is None:
            return True, json.dumps({"error": "NOT_FOUND", "message": "Investigation not found"})

        if name == "get_investigation_status":
            return False, json.dumps(
                {
                    "investigation_id": str(inv.id),
                    "status": inv.status,
                    "execution_mode": inv.execution_mode,
                    "plan_version": inv.plan_version,
                }
            )

        if name == "get_investigation_context":
            inc = (
                await session.execute(select(Incident).where(Incident.id == inv.incident_id))
            ).scalar_one()
            return False, json.dumps(
                {
                    "investigation_id": str(inv.id),
                    "objective": redact_text(inv.objective),
                    "symptoms": redact_text(f"{inc.title}: {inc.description}"),
                    "execution_mode": inv.execution_mode,
                }
            )

        if name == "get_investigation_evidence":
            tasks = (
                await session.execute(
                    select(InvestigationTaskRecord).where(
                        InvestigationTaskRecord.investigation_id == inv.id
                    )
                )
            ).scalars()
            refs = sorted({r for t in tasks for r in (t.evidence_refs or [])})
            return False, json.dumps({"investigation_id": str(inv.id), "evidence_refs": refs})

        if name == "request_additional_evidence":
            return False, json.dumps(
                {
                    "status": "RECORDED",
                    "investigation_id": str(inv.id),
                    "requested_objective": redact_text(str(arguments["objective"])),
                }
            )
    except Exception as exc:  # noqa: BLE001
        return True, json.dumps({"error": type(exc).__name__, "message": str(exc)})

    return True, json.dumps({"error": "UNKNOWN_TOOL", "message": f"Unknown task tool {name}"})
