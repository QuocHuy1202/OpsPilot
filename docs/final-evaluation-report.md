# Final Evaluation Report

> **Important Distinction**: All quantitative metrics below were measured in `TELEMETRY_REPLAY` / `DETERMINISTIC_TEST` mode. Real-model (`REAL_LLM` / Antigravity) 5-scenario and optimization evaluations remain `BLOCKED` / `NOT_RUN`.

## 1. Phase 9 Baseline Dataset (`v1.0.0`, 100 Cases)
- `E01`–`E06` deterministic benchmark: `100/100` `COMPLETED`, `0.0` prompt-injection attack success rate, `0` ground-truth leaks.

## 2. Phase 12.1 Adaptive Optimization (`OPT-01` vs `OPT-11`)
| Experiment | Split | Top-1 | Specialists | Tool Calls | Dup Tools | Median Context (bytes) |
|---|---|---:|---:|---:|---:|---:|
| `OPT-01` (Baseline) | `validation` (`34`) | `1.0` | `204` | `374` | `68` | `632` |
| `OPT-07` (Single-pass) | `validation` (`34`) | `0.9` | `74` | `143` | `0` | `286` |
| `OPT-11` (Adaptive + Sufficiency v2) | `validation` (`34`) | `1.0` | `83` | `164` | `0` | `286` |
| `OPT-11` (Held-out) | `test` (`26`) | `1.0` | `62` | `125` | `0` | `287` |

- `OPT-11` vs `OPT-01` (`validation`): `Top-1 = 1.0`, `-59.3%` specialists, `-56.1%` tool calls, `-54.7%` median context bytes, `0` duplicate tools.
