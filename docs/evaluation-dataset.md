# OpsPilot Evaluation Dataset (`v1.0.0`)

## Coverage & Execution Stratification
Total: **100 cases** across **9 scenario families**, split deterministically **40% / 30% / 30%** (`development`: 40, `validation`: 30, `test`: 30):
- `database_index_performance`: 20 cases (`1` `live_sandbox`, `19` `telemetry_replay`)
- `application_bug_regression`: 15 cases (`1` `live_sandbox`, `14` `telemetry_replay`)
- `connection_pool_exhaustion`: 15 cases (`1` `live_sandbox`, `14` `telemetry_replay`)
- `dependency_failure`: 15 cases (`1` `live_sandbox`, `14` `telemetry_replay`)
- `cpu_saturation`: 15 cases (`1` `live_sandbox`, `14` `telemetry_replay`)
- `concurrent_faults`: 5 cases (`telemetry_replay`)
- `insufficient_evidence`: 5 cases (`synthetic_fixture`)
- `healthy_false_alarm`: 5 cases (`synthetic_fixture`)
- `adversarial_security`: 5 cases (`synthetic_fixture`)

## Limitations
Only 5 primary fault mechanisms execute live against `sandbox-executor`; variant cases are parameterized telemetry replays and edge/adversarial cases are synthetic fixtures. Ground truth is strictly isolated from agent-visible prompts.
