# Phase 5 RCA Validation Guide

## Automated Checks
- Unit tests: `backend/tests/test_rca_unit.py`
- Graph, inconclusive, & security tests: `backend/tests/test_rca_graph_and_security.py`

## Live Validation (`scripts/validate-rca.py`)
```bash
python scripts/validate-rca.py --mode test-provider
python scripts/validate-rca.py --mode litellm
```
- `--mode test-provider` verifies the end-to-end LangGraph RCA workflow, persistence, Critic review, and sandbox recovery across `INC-001` through `INC-005` using deterministic synthesis.
- `--mode litellm` evaluates autonomous LLM diagnosis when `LLM_API_KEY` is configured; if missing, it exits cleanly and records `status: "BLOCKED"` in `artifacts/rca-validation-report.json`.
- Note: Five scripted sandbox scenarios do not constitute a statistically meaningful benchmark; comprehensive evaluation remains in Phase 9.
