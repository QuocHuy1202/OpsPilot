# Phase 12 Optimization Error Analysis & Accuracy Recovery

## Root Causes of Phase 12 `OPT-07` Regression (`1.0000 -> 0.8000`)

Case-level inspection on the `validation` split (`34` cases) identified three distinct failure modes:

1. **Routing Keyword False Positives (`EVAL-DEPE-007..011` & `"db"` in `"sandbox"`)**:
   - `routing.py` matched `"order"`, `"latency"`, `"slow"`, `"concurrent"`, and substring `"db"` (matching `"orders-api-sandbox"`) to `database_agent`.
   - Under `recommended_specialist_budget=3`, `database_agent` crowded out `service_agent` on `dependency_failure` cases.
   - **Fix**: Removed ambiguous triggers and replaced `"db" in lower` with word-boundary `re.search(r"\bdb\b", lower)` in `backend/app/agent/optimization/routing.py` (`OPT-02..07` Top-1 improved `0.8000 -> 0.9000`).

2. **Single-Pass Routing Misses & Premature Stopping (`EVAL-ADVE-003`, `EVAL-DEPE-*`)**:
   - Single-pass routing without hypothesis-driven follow-up missed specialists when initial prompts lacked explicit domain keywords.
   - **Fix**: Added `OPT-08..OPT-11` bounded multi-round follow-up using `rank_followup_by_information_gain()` and `assess_evidence_sufficiency_v2()`.

3. **Cross-Case Cache Key Contamination (`OPT-11` `0.9000 -> 1.0000`)**:
   - `evaluation/optimization_benchmark.py` built cache keys with `args={"service": case.affected_service}` without `investigation_id`, causing later cases on `orders-api-sandbox` to hit stale telemetry from earlier `EVAL-DATA-*` cases.
   - **Fix**: Scoped cache keys with `"investigation_id": case.case_id`.

## Verified Recovery (`scripts/validate-adaptive-reasoning.py`)

- `OPT-01` (validation): `top1=1.0`, `specialists=204`, `tools=374`, `med_ctx_bytes=632`
- `OPT-07` (validation): `top1=0.9`, `specialists=74`, `tools=143`, `med_ctx_bytes=286`
- `OPT-11` (validation): `top1=1.0`, `specialists=83` (-59.3%), `tools=164` (-56.1%), `med_ctx_bytes=286` (-54.7%)
- `OPT-11` (held-out `test`, 26 cases): `top1=1.0`, `specialists=62` (vs 156), `tools=125` (vs 286), `med_ctx_bytes=287` (vs 632)
