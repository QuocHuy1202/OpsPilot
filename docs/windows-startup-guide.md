# Windows Startup Guide

## Unified Commands
- **Start**: `powershell -ExecutionPolicy Bypass -File scripts/start-opspilot.ps1`
- **Status**: `powershell -ExecutionPolicy Bypass -File scripts/status-opspilot.ps1`
- **Stop (preserve DB/Redis volumes)**: `powershell -ExecutionPolicy Bypass -File scripts/stop-opspilot.ps1`

## Connecting Antigravity IDE (Google AI Pro)
1. Start OpsPilot with `scripts/start-opspilot.ps1`.
2. Open `http://localhost:15173` and log in.
3. Configure Antigravity MCP to `http://localhost:18000/api/v1/workspaces/<WORKSPACE_ID>/mcp/agent` with your workspace Bearer JWT.
4. Start an investigation in `antigravity_interactive` mode and instruct Antigravity to claim & complete pending tasks using `.agent/skills/opspilot-investigator/SKILL.md`.
