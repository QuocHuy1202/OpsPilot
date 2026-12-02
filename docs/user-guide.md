# OpsPilot User Guide

## 1. Starting OpsPilot (Windows)
Run the unified startup script from the repository root:
```powershell
.\scripts\start-opspilot.ps1
```
Check status at any time with `.\scripts\status-opspilot.ps1` and stop cleanly (preserving database volumes) with `.\scripts\stop-opspilot.ps1`.

## 2. Accessing the Unified Interface
- **AI Assistant**: `http://localhost:15173/assistant`
- **Proactive Monitoring & Alerts**: `http://localhost:15173/monitoring`
- **Investigations & Agent Studio**: `http://localhost:15173/investigations` and `http://localhost:15173/agent-studio`
- **API Docs**: `http://localhost:18000/api/docs`

## 3. Using the AI Assistant with Google Antigravity
1. Open `/assistant` and select your target service (e.g., `orders-api-sandbox`).
2. For quick read-only checks (health, metrics, logs, slow SQL), ask naturally:
   - *"Check health of orders-api-sandbox"*
   - *"Show pending approval status"*
3. To run a full Multi-Agent investigation:
   - Select runtime `antigravity_interactive` (or `deterministic_test` for offline validation).
   - Ask: *"Investigate why orders-api-sandbox is slow"*.
   - In `antigravity_interactive` mode, OpsPilot creates pending MCP tasks (`WAITING_FOR_USER`) and displays a copyable instruction for Antigravity IDE to claim and submit findings via MCP.
   - Review RCA, Critic verdict, and Remediation recommendations; approve mutations explicitly in `/approvals`.
