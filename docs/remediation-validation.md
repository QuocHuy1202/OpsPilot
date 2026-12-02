# Phase 6 Remediation Validation

## Automated Tests
- Unit tests: `backend/tests/test_remediation_unit.py`
- Graph interrupt/resume, reconciliation, rollback, & security tests: `backend/tests/test_remediation_graph_and_security.py`

## Live Validation (`scripts/validate-remediation.py`)
```bash
python scripts/validate-remediation.py --mode test-provider
python scripts/validate-remediation.py --mode litellm
```
- `--mode test-provider` validates the full Investigate -> RCA -> Eligibility -> Plan -> Approval (independent approver) -> Execute -> Post-Check flow across `INC-001`..`INC-005`, plus negative security checks (self-approval blocked, unapproved execution blocked).
- `--mode litellm` reports `BLOCKED` when `LLM_API_KEY` is not configured.
