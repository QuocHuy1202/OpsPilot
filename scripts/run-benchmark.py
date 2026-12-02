"""CLI runner for reproducible OpsPilot Phase 9 benchmarks."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.configurations.experiments import (  # noqa: E402
    EvaluationBudgetPolicy,
    get_experiment_configurations,
)
from evaluation.reports.report_generator import write_evaluation_artifacts  # noqa: E402
from evaluation.runners.benchmark_runner import run_benchmark_experiment  # noqa: E402
from evaluation.schemas.contracts import DatasetSplit, ExecutionMode  # noqa: E402
from evaluation.statistics.stats import compare_runs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OpsPilot Phase 9 Evaluation Benchmark")
    parser.add_argument(
        "--mode",
        choices=["deterministic_test", "real_llm", "telemetry_replay", "synthetic_fixture"],
        default="deterministic_test",
    )
    parser.add_argument("--suite", choices=["smoke", "full"], default="smoke")
    parser.add_argument("--experiment", default="all", help="E01..E06 or all")
    parser.add_argument("--split", choices=["development", "validation", "test"], default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-paid", action="store_true")
    parser.add_argument("--max-cost-usd", type=float, default=0.0)
    parser.add_argument("--output-dir", default="artifacts/evaluation")
    args = parser.parse_args()

    mode_map: dict[str, ExecutionMode] = {
        "deterministic_test": "DETERMINISTIC_TEST",
        "real_llm": "REAL_LLM",
        "telemetry_replay": "TELEMETRY_REPLAY",
        "synthetic_fixture": "SYNTHETIC_FIXTURE",
    }
    exec_mode = mode_map[args.mode]
    configs = get_experiment_configurations(execution_mode=exec_mode)
    selected_ids = list(configs.keys()) if args.experiment == "all" else [args.experiment]

    budget = EvaluationBudgetPolicy(
        confirm_paid_execution=args.confirm_paid,
        max_estimated_cost_usd=args.max_cost_usd,
    )

    runs = []
    split_val: DatasetSplit | None = args.split
    for eid in selected_ids:
        if eid not in configs:
            print(f"Unknown experiment ID: {eid}")
            return 2
        run = run_benchmark_experiment(
            configs[eid],
            split=split_val,
            suite=args.suite,
            budget=budget,
            dry_run=args.dry_run,
        )
        runs.append(run)
        print(
            f"[{eid}] status={run.status} mode={run.execution_mode} "
            f"cases={run.completed_cases}/{run.total_cases}"
        )

    comparison = compare_runs(runs)
    artifacts = write_evaluation_artifacts(Path(args.output_dir), runs=runs, comparison=comparison)
    print(f"Generated {len(artifacts)} artifacts in {args.output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
