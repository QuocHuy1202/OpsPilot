# MCP & LiteLLM Integration (Phase 3)

## 1. MCP Server (`backend/app/mcp/server.py`)

- Built with official `mcp` Python SDK (`1.30.0`).
- **Streamable HTTP JSON-RPC Endpoint:** `POST /api/v1/workspaces/{workspace_id}/mcp`
  - Requires `Authorization: Bearer <JWT>` and `WorkspaceMember` membership.
  - Supports `initialize`, `notifications/initialized`, `tools/list`, and `tools/call`.
- **Stdio Transport (Dev):** `python -m app.mcp.server --workspace-id <UUID> --token <JWT>` (validates JWT and workspace membership before serving).
- Both transports reuse `ToolRegistry` and `ToolExecutionGateway` directly.

## 2. LiteLLM Tool Schema Adapter (`backend/app/agent/tool_adapter.py`)

- `to_litellm_tools(registry, role=...)`: Converts permission-filtered `read_only` tools into OpenAI/LiteLLM function-calling schemas without exposing credentials or ground truth.
- `execute_litellm_tool_call(tool_call, context=..., session=...)`: Validates tool name and JSON arguments, then delegates to `ToolExecutionGateway` with `execution_source="litellm"`.
