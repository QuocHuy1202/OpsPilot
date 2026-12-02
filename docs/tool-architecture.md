# Tool Architecture (Phase 3)

## 1. Execution Flow

All invocation paths (**REST API**, **MCP Server**, and **LiteLLM Tool Adapter**) converge on a single `ToolExecutionGateway` backed by `ToolRegistry`:

```mermaid
flowchart LR
    REST["REST /tools/{name}/execute"] --> GW["ToolExecutionGateway"]
    MCP["MCP /mcp (tools/call)"] --> GW
    LLM["LiteLLM Tool Adapter"] --> GW
    GW --> REG["ToolRegistry (20 read_only tools)"]
    GW --> POL["Policy, RBAC & Budget Gate"]
    GW --> PROV["Providers (Prometheus, Logs, sandbox_readonly, Git, Health, OTel)"]
    GW --> DB[("App PostgreSQL (tool_calls, audit_logs)")]
```

## 2. Gateway Lifecycle

`RECEIVED -> VALIDATING -> AUTHORIZING -> EXECUTING -> NORMALIZING -> PERSISTING -> COMPLETED`

- **Authorization:** `ExecutionContext` is resolved server-side from Bearer JWT + `WorkspaceMember`. Only `read_only` tools are permitted in Phase 3.
- **Resilience:** Bounded retries (`max_retries=1`) apply only to transient `TIMEOUT`/`UNAVAILABLE` errors on read tools, never on authorization or input errors.
- **Adding a New Tool:** Define a Pydantic `BaseModel` input schema, implement an async `ToolHandler` returning `ProviderOutput`, and register a `ToolDefinition` in `backend/app/tools/catalog.py`. No REST, MCP, or LiteLLM adapter duplication is needed.
