# Release Checklist (`v1.0.0-rc.2`)

- [x] **Existing Functionality Preserved**: Backend CI (`ruff`, `mypy`, `pytest`) and Frontend CI (`prettier`, `eslint`, `tsc`, `vitest`, `vite build`) pass.
- [x] **Security Regression Suite**: Cross-workspace, conversation ownership, lease/version, and safety invariants verified.
- [x] **Phase 12.1 Graph Integration**: `compute_adaptive_routing`, `assess_evidence_sufficiency_v2`, `rank_followup_by_information_gain` wired into `graph.py`.
- [x] **Phase 13 Validation Suite**: `scripts/validate-phase13.py` passed.
- [x] **Unified Startup Scripts**: `start-opspilot.ps1`, `stop-opspilot.ps1`, `status-opspilot.ps1` verified against live Docker stack.
- [ ] **Real Antigravity `INC-001` Pilot**: `BLOCKED` awaiting user MCP connection and Google AI Pro quota authorization.
- [ ] **Playwright Browser E2E**: `BLOCKED` (`playwright` not installed locally).

**Release Decision**: Retain **`v1.0.0-rc.2`** (do not promote to `v1.0.0` until at least one real Antigravity investigation pilot and Playwright E2E pass).
