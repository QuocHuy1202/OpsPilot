"""Phase 9 end-to-end evaluation & API/dashboard validation script."""

import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.configurations.experiments import (  # noqa: E402
    EvaluationBudgetPolicy,
    get_experiment_configurations,
)
from evaluation.datasets.catalog import (  # noqa: E402
    build_dataset_manifest,
    check_ground_truth_leakage,
    load_agent_visible_dataset,
    load_ground_truth_map,
)
from evaluation.datasets.memory_retrieval_eval import (  # noqa: E402
    get_memory_retrieval_eval_cases,
    score_memory_retrieval,
)
from evaluation.reports.report_generator import write_evaluation_artifacts  # noqa: E402
from evaluation.runners.benchmark_runner import run_benchmark_experiment  # noqa: E402
from evaluation.statistics.stats import compare_runs  # noqa: E402

BASE_URL = "http://localhost:18000"


def main() -> int:
    # 1. Dataset & Ground-truth isolation
    ds = load_agent_visible_dataset(suite="full")
    gt_map = load_ground_truth_map()
    manifest = build_dataset_manifest()
    assert ds.metadata.total_cases == 100
    assert manifest["metadata"]["unique_scenario_families"] == 9
    for c in ds.cases:
        leaks = check_ground_truth_leakage(
            f"{c.symptom_title} {c.symptom_description}", gt_map[c.case_id]
        )
        assert not leaks, f"Leak detected in {c.case_id}: {leaks}"
    print("PASS: Dataset (100 cases, 9 families) & ground-truth isolation verified.")

    # 2. E01-E06 Deterministic Benchmark + Cancellation + Resume + Budget
    configs = get_experiment_configurations(execution_mode="DETERMINISTIC_TEST")
    runs = [run_benchmark_experiment(configs[eid], suite="full") for eid in sorted(configs)]
    for r in runs:
        assert r.status == "COMPLETED"
        assert r.completed_cases == 100
    comp = compare_runs(runs)
    assert comp.comparable is True
    artifacts = write_evaluation_artifacts(Path("artifacts/evaluation"), runs=runs, comparison=comp)
    assert len(artifacts) >= 8
    print("PASS: E01-E06 full 100-case deterministic benchmark & artifacts verified.")

    # 3. Cancel & Resume + Budget Exhaustion + REAL_LLM fail-closed
    partial = run_benchmark_experiment(configs["E06"], suite="smoke", cancel_after_cases=3)
    assert partial.status == "CANCELLED" and partial.completed_cases == 3
    resumed = run_benchmark_experiment(configs["E06"], suite="smoke", existing_run=partial)
    assert resumed.status == "COMPLETED" and resumed.completed_cases == 9

    budget_stop = run_benchmark_experiment(
        configs["E06"],
        suite="smoke",
        budget=EvaluationBudgetPolicy(max_llm_calls=4),
    )
    assert budget_stop.status == "PARTIALLY_COMPLETED"

    real_configs = get_experiment_configurations(execution_mode="REAL_LLM")
    real_blocked = run_benchmark_experiment(real_configs["E06"], suite="smoke")
    assert real_blocked.status == "BLOCKED"
    print("PASS: Cancel/resume, budget exhaustion, and REAL_LLM fail-closed verified.")

    # 4. Memory Retrieval Eval
    mem_scores = score_memory_retrieval(get_memory_retrieval_eval_cases(), top_k=3)
    assert mem_scores["stale_exclusion_rate"] == 1.0
    assert mem_scores["cross_workspace_leakage_rate"] == 0.0
    print("PASS: Memory retrieval evaluation verified:", mem_scores)

    # 5. Evaluation API RBAC (approver/admin allowed, investigator denied)
    with httpx.Client(timeout=10.0) as client:
        inv_login = client.post(
            f"{BASE_URL}/api/v1/auth/login",
            json={"email": "investigator@opspilot.local", "password": "DevInvestigator123!"},
        ).json()
        inv_tok = inv_login["access_token"]
        ws_id = inv_login["user"]["workspaces"][0]["workspace_id"]
        denied = client.get(
            f"{BASE_URL}/api/v1/workspaces/{ws_id}/evaluations/datasets",
            headers={"Authorization": f"Bearer {inv_tok}"},
        )
        assert denied.status_code == 403, f"Expected 403 for investigator, got {denied.status_code}"

        apr_login = client.post(
            f"{BASE_URL}/api/v1/auth/login",
            json={"email": "approver@opspilot.local", "password": "DevApprover123!"},
        ).json()
        apr_tok = apr_login["access_token"]
        for ep in ("datasets", "experiments", "runs", "comparisons"):
            ok = client.get(
                f"{BASE_URL}/api/v1/workspaces/{ws_id}/evaluations/{ep}",
                headers={"Authorization": f"Bearer {apr_tok}"},
            )
            assert ok.status_code == 200, f"GET {ep} failed: {ok.status_code} {ok.text}"
    print("PASS: Evaluation REST API RBAC & endpoints verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
