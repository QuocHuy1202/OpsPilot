# Antigravity Runtime Validation (Phase 11.1)

## Verified Environment
- **Antigravity IDE**: Installed (`1.107.0` at `%LOCALAPPDATA%\Programs\Antigravity IDE\resources\app\product.json`).
- **Antigravity CLI (`agy`)**: `NOT_INSTALLED` on host `PATH` (note: `NOT_INSTALLED != UNSUPPORTED`).
- **Codex CLI (`codex`)**: `NOT_INSTALLED` on host `PATH`.

## Supported Execution Modes
- `antigravity_interactive`: `INTERACTIVE_READY` (Google AI Pro via Antigravity IDE + `POST /api/v1/workspaces/{id}/mcp/agent`, `29` tools).
- `antigravity_delegated`: `NOT_INSTALLED` until official `agy` CLI + connector are installed and verified.
- `codex_app_server`: `UNSUPPORTED` / `NOT_INSTALLED` until `codex` CLI + Sign in with ChatGPT are configured.

## LangGraph Dynamic Resume
`run_specialist_node` in `backend/app/agent/graph.py` integrates external runtimes via LangGraph `interrupt(...)`, persisting `InvestigationTaskRecord` (`PENDING`) and resuming from checkpoint (`Command(resume=...)`) when `submit_external_task_result` completes all pending tasks for the round.
