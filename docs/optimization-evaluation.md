# Phase 12 Optimization Evaluation (`OPT-01`–`OPT-07`)

> **Important**: Results below were measured on the `validation` split (`34` cases) via `scripts/benchmark-optimization.py` (`TELEMETRY_REPLAY` / `DETERMINISTIC_TEST`). Held-out `test` cases were not used for tuning. Real Antigravity / `REAL_LLM` optimization evaluation remains `NOT_RUN` / `BLOCKED`.

| Experiment | Mode | Top-1 | Specialists | Tool Calls | Dup Tools | Cache Hits | Median Context (bytes) |
|---|---|---|---|---|---|---|---|
| `OPT-01` (Baseline) | `baseline` | `1.0000` | `204` | `374` | `68` | `0` | `632` |
| `OPT-02` (Routing) | `optimized` | `0.8000` | `117` | `245` | `68` | `0` | `558` |
| `OPT-03` (+ Dedup) | `optimized` | `0.8000` | `83` | `177` | `0` | `0` | `426` |
| `OPT-04` (+ Cache) | `optimized` | `0.8000` | `83` | `42` | `0` | `135` | `648` |
| `OPT-05` (+ Compress) | `optimized` | `0.8000` | `83` | `42` | `0` | `135` | `445` |
| `OPT-06` (+ Early Stop) | `optimized` | `0.8000` | `83` | `42` | `0` | `135` | `648` |
| `OPT-07` (Full) | `optimized` | `0.8000` | `83` | `42` | `0` | `135` | `445` |

## Measured Reductions & Trade-Offs (`OPT-01` vs `OPT-07`)
- **Specialist invocations**: `-59.31%` (`204` -> `83`)
- **Tool calls**: `-88.77%` (`374` -> `42`, with `135` cache hits and `0` duplicate tools)
- **Median context size**: `-29.59%` (`632` -> `445` bytes)
- **Observed Trade-Off**: In single-pass symptom routing without LLM follow-up, `OPT-07` `Top-1` was `0.8000` vs `1.0000` in `OPT-01` (`baseline`) when ambiguous symptom strings omitted domain keywords.
