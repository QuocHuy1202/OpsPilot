# OpsPilot Technical Demo Script (5 Minutes)

1. **Unified Startup**: Run `.\scripts\start-opspilot.ps1` to verify Docker, API readiness, worker/scheduler, and Antigravity runtime status.
2. **Conversational Assistant (`/assistant`)**:
   - Ask *"Check health of orders-api-sandbox"* -> `ToolExecutionGateway` executes read-only health check and returns grounded evidence.
   - Ask *"Investigate why orders-api-sandbox is slow"* -> creates incident & LangGraph investigation (in `antigravity_interactive`, shows `WAITING_FOR_USER` + copyable MCP instruction; in `deterministic_test`, runs end-to-end).
3. **Multi-Agent & Agent Studio (`/investigations`, `/agent-studio`)**:
   - Inspect hierarchical Supervisor–Worker DAG, `Adaptive Reasoning & Optimization Telemetry` card, RCA hypotheses, and Critic verdict.
4. **Human Approval & Verification (`/approvals`)**:
   - Demonstrate `ALLOW_SELF_APPROVAL=false` and `plan_hash`-bound sandbox remediation + recovery attribution.
5. **Proactive Monitoring & Notifications (`/monitoring`)**:
   - Show deterministic rule evaluation, deduplicated alert, `NOTIFY_ONLY` default, scheduled health job, and Notification Center unread badge.

> **Demo Disclosure**: Clearly state when demonstrating in `deterministic_test` vs `antigravity_interactive` real AI mode.
