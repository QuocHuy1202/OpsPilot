# Antigravity Interactive MCP Setup (Windows + Google AI Pro)

## 1. Verify Installed Environment
Run on Windows PowerShell:
```powershell
.\scripts\check-antigravity-runtime.ps1
```
Verified on this machine: **Antigravity IDE `1.107.0`** is installed under `%LOCALAPPDATA%\Programs\Antigravity IDE`. Standalone `agy` CLI and `codex` CLI are not installed on `PATH`, so `antigravity_interactive` (MCP) is the active supported subscription mode.

## 2. Start OpsPilot Backend
```powershell
docker compose up -d
```

## 3. Connect Antigravity IDE to OpsPilot MCP
1. Obtain a workspace JWT via `POST http://localhost:18000/api/v1/auth/login`.
2. Configure your Antigravity MCP client to point to:
   `http://localhost:18000/api/v1/workspaces/<WORKSPACE_ID>/mcp/agent`
   with header `Authorization: Bearer <ACCESS_TOKEN>`.
3. In OpsPilot UI (`/incidents`), start an investigation with `execution_mode = "antigravity_interactive"` (status becomes `WAITING_FOR_USER`).
4. In Antigravity IDE, use the `.agent/skills/opspilot-investigator/SKILL.md` workflow:
   > *"Connect to OpsPilot, claim the next available investigation task, perform the assigned Agent role using authorized MCP tools, and submit the structured result."*

## 4. Unattended Operation Note
Unattended background delegation (`antigravity_delegated`) requires the standalone `agy` CLI + `scripts/start-local-agent-connector.ps1` and explicit capability verification. Without `agy` CLI installed, interactive MCP (`antigravity_interactive`) is the supported mode.
