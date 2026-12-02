"""Authenticated MCP server reusing ToolRegistry and ToolExecutionGateway."""

import argparse
import asyncio
import json
from typing import Annotated, Any
from uuid import UUID, uuid4

import jwt
import mcp.types as types
from fastapi import APIRouter, Depends, HTTPException, Request, status
from mcp.server.lowlevel import NotificationOptions, Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.deps import require_workspace_role
from app.core.security import decode_access_token
from app.db.models import User, WorkspaceMember
from app.db.session import get_db_session, get_session_factory
from app.observability.otel import get_current_trace_id
from app.tools.catalog import get_tool_gateway, get_tool_registry
from app.tools.contracts import ExecutionContext

router = APIRouter(prefix="/workspaces/{workspace_id}/mcp", tags=["mcp"])

MCP_PROTOCOL_VERSION = "2025-03-26"


def build_mcp_server(
    *,
    context: ExecutionContext,
    session: AsyncSession,
) -> Server:
    """Create a session-scoped MCP Server bound to a verified ExecutionContext."""
    server = Server("opspilot-tools")
    registry = get_tool_registry()
    gateway = get_tool_gateway()

    @server.list_tools()  # type: ignore[untyped-decorator, no-untyped-call]
    async def handle_list_tools() -> list[types.Tool]:
        allowed = registry.list_tools(role=context.role)
        return [
            types.Tool(
                name=t.name,
                description=t.description,
                inputSchema=t.input_schema.model_json_schema(),
            )
            for t in allowed
        ]

    @server.call_tool()  # type: ignore[untyped-decorator]
    async def handle_call_tool(
        name: str,
        arguments: dict[str, Any] | None,
    ) -> list[types.TextContent]:
        result = await gateway.execute(
            tool_name=name,
            raw_args=arguments or {},
            context=context,
            session=session,
        )
        return [
            types.TextContent(
                type="text",
                text=json.dumps(result.model_dump(mode="json"), default=str),
            )
        ]

    return server


@router.post("")
async def mcp_http_endpoint(
    workspace_id: UUID,
    request: Request,
    member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("viewer", "investigator", "approver", "admin")),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict[str, Any]:
    """Authenticated Streamable HTTP JSON-RPC endpoint for MCP initialize, tools/list, tools/call."""
    try:
        body: dict[str, Any] = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON-RPC payload",
        ) from exc

    rpc_id = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}

    context = ExecutionContext(
        user_id=member.user_id,
        workspace_id=workspace_id,
        role=member.role.name,
        request_id=getattr(request.state, "request_id", str(uuid4())),
        trace_id=get_current_trace_id(),
        execution_source="mcp",
    )

    registry = get_tool_registry()
    gateway = get_tool_gateway()

    if method == "initialize":
        init_res = types.InitializeResult(
            protocolVersion=MCP_PROTOCOL_VERSION,
            capabilities=types.ServerCapabilities(
                tools=types.ToolsCapability(listChanged=False),
            ),
            serverInfo=types.Implementation(name="opspilot-tools", version="0.3.0"),
        )
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": init_res.model_dump(by_alias=True, exclude_none=True),
        }

    if method == "notifications/initialized":
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {}}

    if method == "tools/list":
        allowed = registry.list_tools(role=context.role)
        tools_list = types.ListToolsResult(
            tools=[
                types.Tool(
                    name=t.name,
                    description=t.description,
                    inputSchema=t.input_schema.model_json_schema(),
                )
                for t in allowed
            ]
        )
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": tools_list.model_dump(by_alias=True, exclude_none=True),
        }

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        raw_args = params.get("arguments") or {}
        if not isinstance(raw_args, dict):
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "error": {"code": -32602, "message": "arguments must be an object"},
            }
        result = await gateway.execute(
            tool_name=tool_name,
            raw_args=raw_args,
            context=context,
            session=session,
        )
        is_error = result.status not in ("SUCCESS", "PARTIAL_SUCCESS")
        call_res = types.CallToolResult(
            content=[
                types.TextContent(
                    type="text",
                    text=json.dumps(result.model_dump(mode="json"), default=str),
                )
            ],
            isError=is_error,
        )
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": call_res.model_dump(by_alias=True, exclude_none=True),
        }

    return {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "error": {"code": -32601, "message": f"Unsupported MCP method: {method}"},
    }


async def _run_stdio(*, workspace_id: UUID, token: str) -> None:
    """Run authenticated MCP server over stdio for local development."""
    try:
        payload = decode_access_token(token)
        user_id = UUID(str(payload.get("sub", "")))
    except (jwt.PyJWTError, ValueError) as exc:
        raise SystemExit("Authentication failed: invalid or expired token") from exc

    factory = get_session_factory()
    async with factory() as session:
        user = (
            await session.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
        ).scalar_one_or_none()
        if user is None:
            raise SystemExit("Authentication failed: user not found")

        member = (
            await session.execute(
                select(WorkspaceMember)
                .options(selectinload(WorkspaceMember.role))
                .where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise SystemExit("Authorization failed: user is not a member of workspace")

        context = ExecutionContext(
            user_id=user.id,
            workspace_id=workspace_id,
            role=member.role.name,
            request_id=str(uuid4()),
            execution_source="mcp",
        )
        server = build_mcp_server(context=context, session=session)
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="opspilot-tools",
                    server_version="0.3.0",
                    capabilities=server.get_capabilities(
                        notification_options=NotificationOptions(),
                        experimental_capabilities={},
                    ),
                ),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run OpsPilot authenticated MCP stdio server")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--token", required=True)
    cli_args = parser.parse_args()
    asyncio.run(_run_stdio(workspace_id=UUID(cli_args.workspace_id), token=cli_args.token))
