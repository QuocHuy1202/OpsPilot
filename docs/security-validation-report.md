# Security Validation Report

All mandatory safety invariants remain active and verified by automated tests (`test_phase14_security_and_reliability.py`, `test_phase13_assistant_monitoring.py`, `test_phase11_1_langgraph_resume_and_security.py`, `test_remediation_graph_and_security.py`, `test_sandbox_security.py`):

- `ALLOW_SELF_APPROVAL=false`
- `REQUIRE_APPROVAL_FOR_MUTATIONS=true`
- `ALLOW_PRODUCTION_MUTATIONS=false`
- `REQUIRE_HUMAN_INCIDENT_CLOSURE=true`

Verified controls:
1. **Workspace & Private Conversation Isolation**: Cross-workspace requests and non-owner conversation/run access return `403 Forbidden`.
2. **External Task & Lease Security**: Cross-workspace claims, external connector impersonation, stale `task_version`, and expired leases are rejected.
3. **No Chat-Only Mutation Execution**: Assistant remediation responses only surface pending approvals and link to `/approvals`.
4. **Distributed Scheduler Lock**: Concurrent worker acquisition with active `locked_until` is rejected (`None`), preventing duplicate scheduled runs.
