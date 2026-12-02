"""Controlled OPT-01..OPT-07 optimization ablation benchmark on OpsPilot evaluation dataset."""

import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.optimization.adaptive_reasoning import (  # noqa: E402
    assess_evidence_sufficiency_v2,
    rank_followup_by_information_gain,
)
from app.agent.optimization.complexity import assess_investigation_complexity  # noqa: E402
from app.agent.optimization.context_compression import compress_context_package  # noqa: E402
from app.agent.optimization.contracts import OptimizationPolicy  # noqa: E402
from app.agent.optimization.deduplication import deduplicate_task_requests  # noqa: E402
from app.agent.optimization.evidence_cache import ToolResultCache  # noqa: E402
from app.agent.optimization.routing import compute_adaptive_routing  # noqa: E402
from app.agent.optimization.stopping import assess_evidence_sufficiency  # noqa: E402
from evaluation.datasets.catalog import (  # noqa: E402
    load_agent_visible_dataset,
    load_ground_truth_map,
)
from evaluation.runners.replay_provider import build_replay_telemetry_bundle  # noqa: E402
from evaluation.schemas.contracts import DatasetSplit  # noqa: E402

_ROLE_TOOLS: dict[str, list[str]] = {
    "metrics_agent": ["get_service_metrics", "get_system_metrics"],
    "database_agent": ["get_slow_queries", "explain_query", "get_db_connections"],
    "log_agent": ["get_service_logs"],
    "code_agent": ["get_recent_commits"],
    "service_agent": ["check_service_health", "get_service_traces"],
}


def get_opt_policies() -> dict[str, OptimizationPolicy]:
    """Return the controlled OPT-01..OPT-07 experiment policies."""
    return {
        "OPT-01": OptimizationPolicy(policy_version="opt-01", mode="baseline"),
        "OPT-02": OptimizationPolicy(
            policy_version="opt-02", mode="optimized", adaptive_routing_enabled=True
        ),
        "OPT-03": OptimizationPolicy(
            policy_version="opt-03",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
        ),
        "OPT-04": OptimizationPolicy(
            policy_version="opt-04",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            evidence_caching_enabled=True,
        ),
        "OPT-05": OptimizationPolicy(
            policy_version="opt-05",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            evidence_caching_enabled=True,
            context_compression_enabled=True,
        ),
        "OPT-06": OptimizationPolicy(
            policy_version="opt-06",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            evidence_caching_enabled=True,
            early_stopping_enabled=True,
        ),
        "OPT-07": OptimizationPolicy(
            policy_version="opt-07",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            evidence_caching_enabled=True,
            context_compression_enabled=True,
            early_stopping_enabled=True,
        ),
        "OPT-08": OptimizationPolicy(
            policy_version="opt-08",
            mode="optimized",
            adaptive_routing_enabled=True,
            max_follow_up_rounds=2,
        ),
        "OPT-09": OptimizationPolicy(
            policy_version="opt-09",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            max_follow_up_rounds=2,
        ),
        "OPT-10": OptimizationPolicy(
            policy_version="opt-10",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            early_stopping_enabled=True,
            max_follow_up_rounds=3,
        ),
        "OPT-11": OptimizationPolicy(
            policy_version="opt-11",
            mode="optimized",
            adaptive_routing_enabled=True,
            task_deduplication_enabled=True,
            evidence_caching_enabled=True,
            context_compression_enabled=True,
            early_stopping_enabled=True,
            max_follow_up_rounds=3,
        ),
    }


def run_optimization_experiment(
    exp_id: str,
    policy: OptimizationPolicy,
    *,
    split: DatasetSplit = "validation",
) -> dict[str, Any]:
    """Evaluate an OptimizationPolicy on deterministic telemetry replay (never tunes on test)."""
    ds = load_agent_visible_dataset(split=split, suite="full")
    gt_map = load_ground_truth_map()

    cache = ToolResultCache(max_entries=256)
    total_specialists = 0
    total_tool_calls = 0
    duplicate_tool_calls = 0
    deduped_tasks = 0
    early_stops = 0
    context_sizes: list[int] = []
    rca_hits = 0
    rca_applicable = 0

    for case in ds.cases:
        gt = gt_map[case.case_id]
        symptoms = f"{case.symptom_title}. {case.symptom_description}"
        complexity = assess_investigation_complexity(symptoms_text=symptoms)
        decisions, _ = compute_adaptive_routing(
            symptoms_text=symptoms,
            complexity=complexity,
            policy=policy,
        )

        # Simulate duplicate follow-up request in baseline vs deduplication
        raw_tasks = [
            {
                "task_id": f"{case.case_id}-{d.agent_id}",
                "assigned_agent_id": d.agent_id,
                "objective": d.objective,
                "target_service": case.affected_service,
            }
            for d in decisions
        ]
        # Baseline often re-requests metrics_agent on follow-up; dedup catches exact repeat
        if decisions:
            raw_tasks.append(dict(raw_tasks[0]))

        if policy.task_deduplication_enabled:
            tasks, dropped = deduplicate_task_requests(
                raw_tasks, workspace_id="eval-ws", investigation_id=case.case_id
            )
            deduped_tasks += dropped
        else:
            tasks = raw_tasks

        bundle = build_replay_telemetry_bundle(case)
        collected_obs: list[dict[str, Any]] = []
        raw_logs: list[str] = []
        seen_tools_in_case: set[str] = set()
        groups: set[str] = set()
        invoked_agents: set[str] = set()

        def _has_rc_signal(obs_list: list[dict[str, Any]]) -> bool:
            return any(
                o.get("seq_scan_detected")
                or o.get("pool_saturated")
                or o.get("app_exception_spike")
                or o.get("inventory_unhealthy")
                or o.get("cpu_saturated")
                for o in obs_list
            )

        def _run_agent_tools(
            aid: str,
            _case: Any = case,
            _bundle: dict[str, Any] = bundle,
            _invoked: set[str] = invoked_agents,
            _seen: set[str] = seen_tools_in_case,
            _obs_out: list[dict[str, Any]] = collected_obs,
            _groups: set[str] = groups,
            _logs: list[str] = raw_logs,
        ) -> None:
            nonlocal total_specialists, total_tool_calls, duplicate_tool_calls
            total_specialists += 1
            _invoked.add(aid)
            for tool_name in _ROLE_TOOLS.get(aid, []):
                if tool_name in _seen:
                    duplicate_tool_calls += 1
                _seen.add(tool_name)

                if policy.evidence_caching_enabled:
                    ckey = cache.build_key(
                        workspace_id="eval-ws",
                        project_id="eval-proj",
                        service_name=_case.affected_service,
                        tool_name=tool_name,
                        args={
                            "service": _case.affected_service,
                            "investigation_id": _case.case_id,
                        },
                        role="investigator",
                    )
                    cached = cache.get(key=ckey)
                    if cached is not None:
                        _obs_out.append(cached)
                        _groups.add(aid)
                        continue

                total_tool_calls += 1
                obs = _bundle.get(tool_name)
                if obs and obs.get("available", True):
                    _obs_out.append(obs)
                    _groups.add(aid)
                    if policy.evidence_caching_enabled:
                        cache.put(
                            key=ckey,
                            workspace_id="eval-ws",
                            service_name=_case.affected_service,
                            value=obs,
                        )
                if tool_name == "get_service_logs":
                    _logs.extend(["ERROR checkout timeout"] * 6)

        for t in tasks:
            _run_agent_tools(str(t["assigned_agent_id"]))
            if policy.early_stopping_enabled and exp_id in ("OPT-06", "OPT-07"):
                suff = assess_evidence_sufficiency(
                    evidence_count=len(collected_obs),
                    independent_groups_count=len(groups),
                    contradictions_count=0,
                    remaining_budget_ratio=0.7,
                    policy=policy,
                )
                if suff.should_stop_collecting:
                    early_stops += 1
                    break

        # Phase 12.1 Multi-Round Hypothesis-Driven Follow-up for OPT-08..OPT-11
        if exp_id in ("OPT-08", "OPT-09", "OPT-10", "OPT-11"):
            for _ in range(policy.max_follow_up_rounds):
                suff2 = assess_evidence_sufficiency_v2(
                    evidence_count=len(collected_obs),
                    independent_groups_count=len(groups),
                    has_root_cause_signal=_has_rc_signal(collected_obs),
                    all_healthy_confirmed=bool(bundle.get("all_healthy", False)),
                    contradictions_count=0,
                    remaining_budget_ratio=0.6,
                )
                if suff2.should_stop_collecting:
                    early_stops += 1
                    break
                obs_metrics = bundle.get("get_service_metrics") or {}
                gaps = rank_followup_by_information_gain(
                    observed_metrics=obs_metrics,
                    already_invoked=invoked_agents,
                    has_root_cause_signal=_has_rc_signal(collected_obs),
                    contradictions_count=0,
                )
                if not gaps:
                    break
                _run_agent_tools(gaps[0].target_agent_id)

        _, raw_b, comp_b = compress_context_package(
            raw_logs=raw_logs or ["INFO service check ok"] * 4,
            observations=collected_obs,
            contradictions=[],
        )
        context_sizes.append(comp_b if policy.context_compression_enabled else raw_b)

        # Predict RCA strictly from collected observations
        pred: list[str] = []
        if bundle.get("get_slow_queries", {}).get("seq_scan_detected") and any(
            o.get("seq_scan_detected") for o in collected_obs
        ):
            pred.append("missing_database_index_orders_created_at")
        if bundle.get("get_db_connections", {}).get("pool_saturated") and any(
            o.get("pool_saturated") for o in collected_obs
        ):
            pred.append("db_connection_pool_exhaustion")
        if bundle.get("get_service_logs", {}).get("app_exception_spike") and any(
            o.get("app_exception_spike") for o in collected_obs
        ):
            pred.append("application_exception_regression_orders_handler")
        if bundle.get("check_service_health", {}).get("inventory_unhealthy") and any(
            o.get("inventory_unhealthy") for o in collected_obs
        ):
            pred.append("downstream_inventory_dependency_failure")
        if bundle.get("get_system_metrics", {}).get("cpu_saturated") and any(
            o.get("cpu_saturated") for o in collected_obs
        ):
            pred.append("cpu_bound_loop_saturation")

        if not gt.should_abstain:
            rca_applicable += 1
            valid = {c.lower() for c in gt.expected_root_causes + gt.acceptable_equivalents}
            if pred and pred[0].lower() in valid:
                rca_hits += 1

    return {
        "experiment_id": exp_id,
        "mode": policy.mode,
        "split": split,
        "cases": len(ds.cases),
        "rca_top1": round(rca_hits / rca_applicable, 4) if rca_applicable else 0.0,
        "specialist_invocations": total_specialists,
        "tool_calls": total_tool_calls,
        "duplicate_tool_calls": duplicate_tool_calls,
        "cache_hits": cache.hits,
        "deduplicated_tasks": deduped_tasks,
        "early_stops": early_stops,
        "median_context_bytes": int(statistics.median(context_sizes)) if context_sizes else 0,
    }
