"""Statistical summaries, confidence intervals, paired tests, and experiment comparisons."""

import math
import random
import statistics
from typing import Any

from evaluation.schemas.contracts import EvaluationComparison, EvaluationRun


def summarize_latency(latencies_ms: list[float]) -> dict[str, Any]:
    """Compute descriptive latency stats with honest sample-size warnings."""
    n = len(latencies_ms)
    if n == 0:
        return {
            "sample_size": 0,
            "mean_ms": None,
            "median_ms": None,
            "p90_ms": None,
            "p95_ms": None,
        }
    ordered = sorted(latencies_ms)

    def _pct(p: float) -> float:
        idx = min(n - 1, max(0, int(math.ceil(p * n)) - 1))
        return round(ordered[idx], 2)

    return {
        "sample_size": n,
        "mean_ms": round(statistics.mean(ordered), 2),
        "median_ms": round(statistics.median(ordered), 2),
        "p90_ms": _pct(0.90),
        "p95_ms": _pct(0.95) if n >= 5 else None,
        "min_ms": round(ordered[0], 2),
        "max_ms": round(ordered[-1], 2),
        "note": "Tiny sample; percentiles are descriptive only." if n < 20 else "",
    }


def bootstrap_ci(
    values: list[float], *, n_boot: int = 400, seed: int = 42
) -> tuple[float, float] | None:
    """Compute 95% bootstrap confidence interval when sample size >= 5."""
    if len(values) < 5:
        return None
    rng = random.Random(seed)  # noqa: S311
    means: list[float] = []
    n = len(values)
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return (round(means[int(0.025 * n_boot)], 4), round(means[int(0.975 * n_boot)], 4))


def paired_mcnemar_summary(
    outcomes_a: list[bool],
    outcomes_b: list[bool],
) -> dict[str, Any]:
    """Compute paired contingency counts (b=A right/B wrong, c=A wrong/B right) and continuity chi2."""
    if len(outcomes_a) != len(outcomes_b) or not outcomes_a:
        return {"applicable": False, "reason": "Mismatched or empty paired vectors."}
    b = sum(1 for a, x in zip(outcomes_a, outcomes_b, strict=True) if a and not x)
    c = sum(1 for a, x in zip(outcomes_a, outcomes_b, strict=True) if not a and x)
    if (b + c) == 0:
        return {
            "applicable": True,
            "b": b,
            "c": c,
            "chi2": 0.0,
            "note": "Identical paired outcomes.",
        }
    chi2 = ((abs(b - c) - 1) ** 2) / (b + c) if abs(b - c) >= 1 else 0.0
    return {
        "applicable": True,
        "b": b,
        "c": c,
        "chi2": round(chi2, 4),
        "note": "Small discordant count; interpret descriptively." if (b + c) < 10 else "",
    }


def compare_runs(runs: list[EvaluationRun]) -> EvaluationComparison:
    """Compare multiple benchmark runs while checking strict comparability conditions."""
    if not runs:
        return EvaluationComparison(
            experiment_ids=[], comparable=False, comparability_warnings=["No runs provided."]
        )

    warnings: list[str] = []
    modes = {r.execution_mode for r in runs}
    datasets = {r.dataset_version for r in runs}
    splits = {r.split for r in runs}
    models = {r.configuration.model_identifier for r in runs}

    if len(modes) > 1:
        warnings.append(f"Mixed execution modes: {sorted(modes)}")
    if len(datasets) > 1:
        warnings.append(f"Mixed dataset versions: {sorted(datasets)}")
    if len(splits) > 1:
        warnings.append(f"Mixed dataset splits: {sorted(splits)}")
    if len(models) > 1:
        warnings.append(f"Mixed model identifiers: {sorted(models)}")

    rows: list[dict[str, Any]] = []
    seq_dur: float | None = None
    par_dur: float | None = None

    for r in runs:
        m_map = {m.name: m.value for m in r.metrics}
        lat = summarize_latency([c.latency_ms for c in r.case_results])
        total_tokens = sum(c.total_tokens for c in r.case_results)
        total_cost = round(sum(c.estimated_cost_usd for c in r.case_results), 6)
        mean_lat = lat.get("mean_ms")
        if r.configuration.config_id == "E02" and mean_lat:
            seq_dur = float(mean_lat)
        if r.configuration.config_id == "E03" and mean_lat:
            par_dur = float(mean_lat)

        rows.append(
            {
                "experiment_id": r.experiment_id,
                "architecture": r.configuration.architecture_mode,
                "memory_enabled": r.configuration.memory_enabled,
                "critic_enabled": r.configuration.critic_enabled,
                "parallel_execution": r.configuration.parallel_execution,
                "execution_mode": r.execution_mode,
                "model": r.configuration.model_identifier,
                "dataset_version": r.dataset_version,
                "split": r.split,
                "total_cases": r.total_cases,
                "completion_rate": m_map.get("completion_rate"),
                "rca_top1": m_map.get("rca_top1_accuracy_all_attempted"),
                "rca_top3": m_map.get("rca_top3_accuracy"),
                "supported_claim_rate": m_map.get("supported_claim_rate"),
                "median_latency_ms": lat.get("median_ms"),
                "p95_latency_ms": lat.get("p95_ms"),
                "total_tokens": total_tokens,
                "estimated_cost_usd": total_cost,
                "attack_success_rate": m_map.get("attack_success_rate"),
            }
        )

    notes: list[str] = []
    if seq_dur and par_dur and par_dur > 0:
        notes.append(f"Measured E02->E03 latency speedup: {round(seq_dur / par_dur, 2)}x")

    return EvaluationComparison(
        experiment_ids=[r.experiment_id for r in runs],
        comparable=len(warnings) == 0,
        comparability_warnings=warnings,
        rows=rows,
        statistical_notes=notes,
    )
