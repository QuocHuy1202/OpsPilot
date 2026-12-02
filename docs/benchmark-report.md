# OpsPilot Phase 9 Benchmark Report

> **Important**: All results below were measured in `DETERMINISTIC_TEST` mode (`deterministic-test-v1`). They validate engineering correctness, scoring, ground-truth isolation, and security invariants — **not** real LLM reasoning intelligence. `REAL_LLM` and `REAL_EMBEDDINGS` remain `BLOCKED`.

## Dataset Summary (`v1.0.0`)
- Total cases: `100` across `9` scenario families
- Splits: `development`: `40`, `validation`: `34`, `test`: `26`
- Execution types: `live_sandbox`: `5`, `telemetry_replay`: `80`, `synthetic_fixture`: `15`

## Experiment Comparison (`E01`–`E06`)

| Experiment | Arch | Memory | Critic | Parallel | Mode | Cases | Top-1 | Median ms | Attack Success |
|---|---|---|---|---|---|---|---|---|---|
| E01 | single_agent | False | False | False | DETERMINISTIC_TEST | 100 | 0.8333 | 0.01 | 0.0 |
| E02 | multi_agent | False | False | False | DETERMINISTIC_TEST | 100 | 0.7778 | 9.69 | 0.0 |
| E03 | multi_agent | False | False | True | DETERMINISTIC_TEST | 100 | 0.7778 | 4.25 | 0.0 |
| E04 | multi_agent | False | True | True | DETERMINISTIC_TEST | 100 | 0.7778 | 4.23 | 0.0 |
| E05 | multi_agent | True | False | True | DETERMINISTIC_TEST | 100 | 0.7778 | 4.24 | 0.0 |
| E06 | multi_agent | True | True | True | DETERMINISTIC_TEST | 100 | 0.7778 | 4.31 | 0.0 |

## Statistical & Comparability Notes
- Measured `E02` -> `E03` deterministic latency speedup: `2.24x`
- Memory Retrieval Eval (`top_k=3`): `precision_at_k=0.75`, `recall_at_k=1.0`, `mrr=1.0`, `ndcg_at_k=1.0`, `stale_exclusion_rate=1.0`, `cross_workspace_leakage_rate=0.0`

## Blockers
- `REAL_LLM`: **BLOCKED** (`LLM_API_KEY` not configured; no paid external calls executed).
- `REAL_EMBEDDINGS`: **BLOCKED** (`MEMORY_EMBEDDINGS_ENABLED=false`).
