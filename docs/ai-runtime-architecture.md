# OpsPilot AI Runtime Architecture (Phase 11)

## Supported Execution Modes
- `deterministic_test`: In-process CI/contract test provider (`READY`).
- `litellm`: Pay-as-you-go API key runtime (`NOT_AUTHENTICATED` unless `LLM_API_KEY` is set).
- `antigravity_interactive`: Official Antigravity IDE MCP integration (`READY` when `EXTERNAL_AGENT_RUNTIME_ENABLED=true`).
- `antigravity_delegated`: Requires standalone `agy` CLI + outbound Windows connector (`NOT_INSTALLED` if `agy` absent).
- `codex_app_server`: Optional OpenAI Codex App Server (`UNSUPPORTED` unless `CODEX_RUNTIME_ENABLED=true` and `codex` CLI authenticated via Sign in with ChatGPT).

## Security Boundaries
- External runtimes never bypass `ToolExecutionGateway`, `ALLOW_SELF_APPROVAL=false`, or `ALLOW_PRODUCTION_MUTATIONS=false`.
- Every submitted `evidence_refs` ID is verified against persisted `ToolCall` records in PostgreSQL; fabricated references are rejected with `403`.
- No Google/ChatGPT credentials are ever extracted or stored by OpsPilot.
