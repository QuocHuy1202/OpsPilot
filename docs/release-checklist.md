# Release Checklist (`v1.0.0-rc.2`)

- [x] **Existing Functionality Preserved**: Backend CI (`ruff`, `mypy`, `pytest`) and Frontend CI (`prettier`, `eslint`, `tsc`, `vitest`, `vite build`) pass.
- [x] **Security Regression Suite**: Cross-workspace, conversation ownership, lease/version, and safety invariants verified.
- [x] **Phase 12.1 Graph Integration**: `compute_adaptive_routing`, `assess_evidence_sufficiency_v2`, `rank_followup_by_information_gain` wired into `graph.py`.
- [x] **Phase 13 Validation Suite**: `scripts/validate-phase13.py` passed.
- [x] **Unified Startup Scripts**: `start-opspilot.ps1`, `stop-opspilot.ps1`, `status-opspilot.ps1` verified against live Docker stack.
- [x] **Playwright Browser E2E**: `COMPLETED` (`1 passed (4.5s)` via `@playwright/test` + Chromium against `http://localhost:15173`, 7 screenshots captured).
- [x] **Antigravity MCP Client Config**: Configured `opspilot` in `~/.gemini/config/mcp_config.json` (workspace-scoped investigator JWT).
- [ ] **Real Antigravity `INC-001` Pilot**: `BLOCKED` awaiting MCP server reload in Antigravity IDE and user quota execution.

**Release Decision**: Retain **`v1.0.0-rc.2`** until the real Antigravity `INC-001` pilot completes after MCP reload.
