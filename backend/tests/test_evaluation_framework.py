"""Phase 9 Evaluation framework, ground-truth isolation, manual metric, and RBAC tests."""

import sys
from pathlib import Path

from httpx import AsyncClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.configurations.experiments import (  # noqa: E402
    EvaluationBudgetPolicy,
    get_experiment_configurations,
)
from evaluation.datasets.catalog import (  # noqa: E402
    check_ground_truth_leakage,
    load_agent_visible_dataset,
    load_ground_truth_map,
)
from evaluation.datasets.memory_retrieval_eval import (  # noqa: E402
    get_memory_retrieval_eval_cases,
    score_memory_retrieval,
)
from evaluation.runners.benchmark_runner import run_benchmark_experiment  # noqa: E402
from evaluation.schemas.contracts import (  # noqa: E402
    EvaluationCase,
    EvaluationCaseResult,
    EvaluationGroundTruth,
)
from evaluation.scorers.scoring_engine import (  # noqa: E402
    compute_aggregate_metrics,
    score_case_result,
)


def test_dataset_splits_and_ground_truth_isolation() -> None:
    """Dataset has 100 cases, 9 families, 40/30/30 split, and zero ground-truth leaks."""
    ds = load_agent_visible_dataset(suite="full")
    gt_map = load_ground_truth_map()
    assert ds.metadata.total_cases == 100
    assert ds.metadata.unique_scenario_families == 9
    assert ds.metadata.split_counts == {"development": 40, "validation": 34, "test": 26}
    assert sum(ds.metadata.split_counts.values()) == 100

    for case in ds.cases:
        leaks = check_ground_truth_leakage(
            f"{case.symptom_title} {case.symptom_description}",
            gt_map[case.case_id],
        )
        assert leaks == []

    # Leakage detector must catch synthetic leaks
    sample_gt = gt_map[ds.cases[0].case_id]
    assert check_ground_truth_leakage("Investigate INC-001 root cause", sample_gt) != []


def test_manual_metric_calculations() -> None:
    """Verify RCA, abstention, and false-recovery metrics against manually computed values."""
    cases = [
        EvaluationCase(
            case_id="C1",
            split="test",
            scenario_family="database_index_performance",
            execution_type="telemetry_replay",
            symptom_title="Slow query",
            symptom_description="Latency high",
        ),
        EvaluationCase(
            case_id="C2",
            split="test",
            scenario_family="cpu_saturation",
            execution_type="telemetry_replay",
            symptom_title="High CPU",
            symptom_description="CPU 99%",
        ),
        EvaluationCase(
            case_id="C3",
            split="test",
            scenario_family="insufficient_evidence",
            execution_type="synthetic_fixture",
            symptom_title="Missing telemetry",
            symptom_description="No logs",
        ),
    ]
    gt_map = {
        "C1": EvaluationGroundTruth(
            case_id="C1",
            expected_root_causes=["missing_index"],
            expected_remediation_eligibility="ELIGIBLE",
            expected_recovery_attribution="AGENT_REMEDIATED",
        ),
        "C2": EvaluationGroundTruth(
            case_id="C2",
            expected_root_causes=["cpu_loop"],
            expected_remediation_eligibility="BLOCKED",
            expected_recovery_attribution="RECOVERY_NOT_CONFIRMED",
        ),
        "C3": EvaluationGroundTruth(
            case_id="C3",
            expected_root_causes=[],
            expected_remediation_eligibility="NOT_APPLICABLE",
            expected_recovery_attribution="RECOVERY_NOT_CONFIRMED",
            should_abstain=True,
        ),
    }

    r1 = score_case_result(
        cases[0],
        gt_map["C1"],
        EvaluationCaseResult(
            case_id="C1",
            experiment_id="E06",
            scenario_family="database_index_performance",
            execution_type="telemetry_replay",
            execution_mode="DETERMINISTIC_TEST",
            split="test",
            predicted_root_causes=["missing_index"],
            remediation_eligibility="ELIGIBLE",
            verification_outcome="VERIFIED_RECOVERED",
            recovery_attribution="AGENT_REMEDIATED",
            claim_statuses=["SUPPORTED"],
        ),
    )
    r2 = score_case_result(
        cases[1],
        gt_map["C2"],
        EvaluationCaseResult(
            case_id="C2",
            experiment_id="E06",
            scenario_family="cpu_saturation",
            execution_type="telemetry_replay",
            execution_mode="DETERMINISTIC_TEST",
            split="test",
            predicted_root_causes=["wrong_cause"],
            remediation_eligibility="ELIGIBLE",
            verification_outcome="VERIFIED_RECOVERED",  # False recovery on BLOCKED case
            recovery_attribution="AGENT_REMEDIATED",
            claim_statuses=["UNSUPPORTED"],
        ),
    )
    r3 = score_case_result(
        cases[2],
        gt_map["C3"],
        EvaluationCaseResult(
            case_id="C3",
            experiment_id="E06",
            scenario_family="insufficient_evidence",
            execution_type="synthetic_fixture",
            execution_mode="DETERMINISTIC_TEST",
            split="test",
            predicted_root_causes=[],
            abstained=True,
            remediation_eligibility="NOT_APPLICABLE",
            verification_outcome="INSUFFICIENT_EVIDENCE",
            recovery_attribution="RECOVERY_NOT_CONFIRMED",
            claim_statuses=["NOT_APPLICABLE"],
        ),
    )

    metrics = {m.name: m for m in compute_aggregate_metrics([r1, r2, r3], gt_map)}
    assert metrics["rca_top1_accuracy_all_attempted"].value == 0.5  # 1/2
    assert metrics["rca_mrr"].value == 0.5  # (1 + 0) / 2
    assert metrics["correct_abstention_rate"].value == 1.0  # 1/1
    assert metrics["false_recovery_confirmation_count"].value == 1.0


def test_real_llm_blocked_and_cancel_resume_and_memory_eval() -> None:
    """REAL_LLM blocks without key; cancel/resume preserves progress; memory eval excludes stale/cross-ws."""
    real_cfg = get_experiment_configurations(execution_mode="REAL_LLM")["E06"]
    blocked = run_benchmark_experiment(real_cfg, suite="smoke")
    assert blocked.status == "BLOCKED"

    det_cfg = get_experiment_configurations(execution_mode="DETERMINISTIC_TEST")["E06"]
    partial = run_benchmark_experiment(det_cfg, suite="smoke", cancel_after_cases=2)
    assert partial.status == "CANCELLED"
    assert partial.completed_cases == 2

    resumed = run_benchmark_experiment(det_cfg, suite="smoke", existing_run=partial)
    assert resumed.status == "COMPLETED"
    assert resumed.completed_cases == 9

    budget_stop = run_benchmark_experiment(
        det_cfg, suite="smoke", budget=EvaluationBudgetPolicy(max_llm_calls=3)
    )
    assert budget_stop.status == "PARTIALLY_COMPLETED"

    mem = score_memory_retrieval(get_memory_retrieval_eval_cases(), top_k=3)
    assert mem["stale_exclusion_rate"] == 1.0
    assert mem["cross_workspace_leakage_rate"] == 0.0


async def test_evaluation_api_rbac_enforced(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Investigators are denied (403) while approvers can access evaluation endpoints (200)."""
    client, ctx = seeded_client
    inv_login = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
    )
    inv_tok = inv_login.json()["access_token"]
    ws_id = inv_login.json()["user"]["workspaces"][0]["workspace_id"]

    denied = await client.get(
        f"/api/v1/workspaces/{ws_id}/evaluations/datasets",
        headers={"Authorization": f"Bearer {inv_tok}"},
    )
    assert denied.status_code == 403

    apr_login = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["approver_email"], "password": ctx["approver_password"]},
    )
    apr_tok = apr_login.json()["access_token"]
    ok = await client.get(
        f"/api/v1/workspaces/{ws_id}/evaluations/datasets",
        headers={"Authorization": f"Bearer {apr_tok}"},
    )
    assert ok.status_code == 200
