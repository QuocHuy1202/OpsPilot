# OpsPilot Evaluation Architecture (Phase 9)

## Package Layout
- `evaluation/schemas/contracts.py`: Typed Pydantic contracts (`EvaluationCase`, `EvaluationGroundTruth`, `EvaluationConfiguration`, `EvaluationRun`, `EvaluationCaseResult`, `EvaluationMetric`, `EvaluationComparison`, `EvaluationReport`).
- `evaluation/datasets/catalog.py`: Versioned 100-case dataset (`v1.0.0`), 40/30/30 splits, manifest hashing, and `check_ground_truth_leakage()`.
- `evaluation/datasets/memory_retrieval_eval.py`: Labeled memory retrieval dataset and IR metrics (`Precision@K`, `Recall@K`, `MRR`, `nDCG@K`).
- `evaluation/configurations/experiments.py`: Controlled `E01`–`E06` configurations and `EvaluationBudgetPolicy`.
- `evaluation/baselines/single_agent.py`: Symptom-driven Single-Agent baseline using equivalent budgets.
- `evaluation/runners/replay_provider.py` & `benchmark_runner.py`: Read-only telemetry replay, deterministic execution, cancel/resume, budget enforcement, and `REAL_LLM` fail-closed gate.
- `evaluation/scorers/scoring_engine.py` & `evaluation/statistics/stats.py`: Multidimensional scoring, descriptive latency percentiles, bootstrap CI, McNemar paired checks, and comparability validation.
- `evaluation/reports/report_generator.py`: Persists `artifacts/evaluation/*`.
