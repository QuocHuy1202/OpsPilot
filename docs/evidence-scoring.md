# Evidence Quality Assessment & Heuristic Scoring

## Evidence Quality Assessment
`assess_evidence_quality()` (`backend/app/agent/rca/evidence_assessment.py`) deterministically evaluates each `EvidenceRecord` across:
- `source_reliability`, `data_completeness`, `observation_recency`, `temporal_relevance`
- `directness` (`DIRECT` vs `INDIRECT`), `measurement_validity`, `reproducibility`
- `truncated` & `sampling_limitations`
- `is_tool_error` (tool errors are downgraded to `UNAVAILABLE` unless they represent a valid operational symptom)
- `independence_group`: groups correlated records from the same underlying telemetry source (e.g. multiple Prometheus queries on `orders-api-sandbox`) so they are not double-counted as independent confirmations.

## Heuristic Scoring (`rca-heuristic-v1`)
> **Disclaimer:** Support scores (`0–100`) are **engineering heuristics for relative ranking only**, **not** statistically calibrated probabilities. They are not required to sum to 100 and will be benchmarked in Phase 9.

`score_hypothesis()` combines:
- Supporting strength (`35.0` weight, deduplicated by `independence_group`)
- Independent corroboration (`25.0` weight, scaled up to 3 independent groups)
- Evidence quality (`15.0` weight)
- Temporal consistency (`15.0` weight)
- Causal plausibility (`10.0` weight)
- Penalties for opposing evidence (`-30.0` weight) and missing critical evidence (`-15.0` weight).

## Confidence Assessment
`assess_confidence()` assigns `HIGH`, `MEDIUM`, `LOW`, or `INSUFFICIENT_EVIDENCE` strictly from evidence conditions:
- `HIGH` requires strong supporting evidence, `>= 2` independent corroborating groups, a coherent causal explanation, zero unresolved critical contradictions, coverage of alternative explanations, and no missing critical evidence.
