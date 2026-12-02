"""LiteLLM tool schema adapter converting ToolRegistry definitions to function calling."""

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.tools.catalog import get_tool_gateway, get_tool_registry
from app.tools.contracts import ExecutionContext, ToolError, ToolResultEnvelope, utc_now
from app.tools.gateway import ToolExecutionGateway
from app.tools.registry import ToolRegistry


def to_litellm_tools(
    registry: ToolRegistry | None = None,
    *,
    role: str = "investigator",
) -> list[dict[str, Any]]:
    """Convert permission-filtered read-only tools into LiteLLM/OpenAI tool schemas."""
    reg = registry or get_tool_registry()
    schemas: list[dict[str, Any]] = []
    for tool in reg.list_tools(role=role):
        if tool.risk_class != "read_only":
            continue
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema.model_json_schema(),
                },
            }
        )
    return schemas


async def execute_litellm_tool_call(
    tool_call: dict[str, Any],
    *,
    context: ExecutionContext,
    session: AsyncSession,
    gateway: ToolExecutionGateway | None = None,
) -> ToolResultEnvelope:
    """Validate and forward a model-generated tool call to ToolExecutionGateway."""
    gw = gateway or get_tool_gateway()
    func = tool_call.get("function") or {}
    tool_name = str(func.get("name", ""))
    raw_arguments = func.get("arguments", "{}")

    if isinstance(raw_arguments, str):
        try:
            parsed_args = json.loads(raw_arguments) if raw_arguments.strip() else {}
        except json.JSONDecodeError:
            now = utc_now()
            from uuid import uuid4

            return ToolResultEnvelope(
                tool_call_id=uuid4(),
                tool_name=tool_name or "unknown",
                tool_version="0.0.0",
                status="INVALID_INPUT",
                error=ToolError(
                    code="INVALID_TOOL_ARGUMENTS",
                    message="Model returned malformed JSON arguments",
                ),
                started_at=now,
                completed_at=now,
                duration_ms=0,
                source="litellm-adapter",
            )
    elif isinstance(raw_arguments, dict):
        parsed_args = raw_arguments
    else:
        parsed_args = {}

    litellm_ctx = context.model_copy(update={"execution_source": "litellm"})
    return await gw.execute(
        tool_name=tool_name,
        raw_args=parsed_args,
        context=litellm_ctx,
        session=session,
    )
