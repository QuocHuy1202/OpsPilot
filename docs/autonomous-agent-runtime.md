# Autonomous vs Interactive Agent Runtime Boundaries

- **Interactive (`antigravity_interactive`)**: **Operational**. LangGraph Supervisor dynamically plans tasks, pauses at `WAITING_FOR_USER` via `interrupt()`, and resumes automatically through RCA & Critic once Antigravity submits results via `/mcp/agent`.
- **Autonomous (`antigravity_delegated`)**: **NOT_INSTALLED / BLOCKED** until standalone `agy` CLI is installed on Windows PATH and verified with isolated workspace constraints. OpsPilot never reports `AUTONOMOUS_READY` without verified unattended execution.
