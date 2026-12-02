# Security Policy

## Reporting a Vulnerability
Please report security issues privately to the repository maintainers rather than opening a public issue with exploit details.

## Security Boundaries
- **Default Read-Only Diagnostics**: All 20 investigation tools are read-only and policy-enforced through `ToolExecutionGateway`.
- **Mandatory Human Approval**: Mutations require `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_SELF_APPROVAL=false`, canonical `plan_hash` binding, expiration, and atomic `APPROVED -> CONSUMED` state transition. Casual chat messages (e.g. "OK") never authorize mutations.
- **No Production Mutations in MVP**: `ALLOW_PRODUCTION_MUTATIONS=false` is enforced and validated at startup (`validate_production_safety()`).
- **Mandatory Human Incident Closure**: `REQUIRE_HUMAN_INCIDENT_CLOSURE=true`; resolved monitoring alerts never close incidents automatically.
- **Private Conversation & Workspace Isolation**: Conversations, assistant runs, monitoring rules, alerts, scheduled jobs, and notifications are strictly workspace-scoped; private conversations return `403` to other non-admin users.
- **External Runtime Sandboxing**: External MCP agents cannot access arbitrary shell execution, raw SQL, host Docker sockets, or credentials; task claims use versioned leases and schema validation.
- **Ground-Truth Isolation**: Evaluator ground truth in `evaluation/` is isolated from agent prompts, runtime containers, and investigator-accessible APIs.
- **Fail-Closed Startup**: `staging` and `production` environments reject placeholder secrets (`CHANGE_ME`), wildcard CORS, or unsafe mutation flags at startup.
