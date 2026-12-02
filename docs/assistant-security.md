# Assistant Security Controls

Phase 13 preserves all mandatory OpsPilot safety invariants:
- `ALLOW_SELF_APPROVAL=false`
- `REQUIRE_APPROVAL_FOR_MUTATIONS=true`
- `ALLOW_PRODUCTION_MUTATIONS=false`
- `REQUIRE_HUMAN_INCIDENT_CLOSURE=true`

Additional Phase 13 protections:
- **Private Conversation Isolation**: Non-admin users receive `403 Forbidden` when accessing another user's conversation or run.
- **No Chat-Based Mutation Authorization**: Saying "OK" or "approve" in chat never executes remediation; explicit independent approval via `/approvals` is required.
- **Untrusted Data Handling**: User prompts, telemetry, and external Agent output are never rendered as raw executable HTML (`ContentBlock` schema validation).
- **No Token-in-URL SSE**: SSE endpoints (`/assistant/runs/{id}/events`) use `Authorization` headers and `Last-Event-ID`.
