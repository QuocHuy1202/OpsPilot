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

## Phase 12.1 Recovery (`OPT-08`–`OPT-11`)

After fixing false-positive `"order"`/`"latency"`/`"slow"`/`"concurrent"` DB triggers in `routing.py`, isolating `ToolResultCache` keys per `investigation_id`, and adding bounded hypothesis-driven follow-up (`adaptive_reasoning.py`):

| Experiment | Mode | Split | Top-1 | Specialists | Tool Calls | Dup Tools | Median Context (bytes) |
|---|---|---|---|---|---|---|---|
| `OPT-01` (Baseline) | `baseline` | `validation` (`34`) | `1.0` | `204` | `374` | `68` | `632` |
| `OPT-07` (Single-pass) | `optimized` | `validation` (`34`) | `0.9` | `74` | `143` | `0` | `286` |
| `OPT-08` (+ Multi-round) | `optimized` | `validation` (`34`) | `1.0` | `115` | `230` | `68` | `576` |
| `OPT-09` (+ Dedup) | `optimized` | `validation` (`34`) | `1.0` | `81` | `162` | `0` | `449` |
| `OPT-10` (+ Cache) | `optimized` | `validation` (`34`) | `1.0` | `83` | `164` | `0` | `449` |
| `OPT-11` (+ Compress + Sufficiency v2) | `optimized` | `validation` (`34`) | `1.0` | `83` | `164` | `0` | `286` |
| `OPT-11` (Held-out) | `optimized` | `test` (`26`) | `1.0` | `62` | `125` | `0` | `287` |

- **Phase 12.1 `OPT-11` vs `OPT-01` (`validation`)**: Top-1 `1.0` (100% recovered), specialists `-59.3%`, tool calls `-56.1%`, duplicate tools `68 -> 0`, median context `-54.7%`.
