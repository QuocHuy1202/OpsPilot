"""Deterministic anomaly detection (never treats missing telemetry as healthy)."""

import statistics
from dataclasses import dataclass


@dataclass(frozen=True)
class AnomalyEvaluation:
    """Result of deterministic threshold / rolling baseline evaluation."""

    status: str  # "NORMAL", "ANOMALY", "INSUFFICIENT_DATA", "TELEMETRY_UNAVAILABLE"
    anomalous: bool
    observed_value: float | None
    baseline_mean: float | None
    sample_count: int
    reason: str


def _compare(value: float, comparison: str, threshold: float) -> bool:
    if comparison == "gt":
        return value > threshold
    if comparison == "gte":
        return value >= threshold
    if comparison == "lt":
        return value < threshold
    if comparison == "lte":
        return value <= threshold
    return False


def evaluate_samples(
    *,
    samples: list[float],
    comparison: str,
    threshold: float,
    min_samples: int = 1,
    consecutive_required: int = 1,
    telemetry_available: bool = True,
) -> AnomalyEvaluation:
    """Evaluate samples using deterministic threshold + consecutive violation rules."""
    if not telemetry_available:
        return AnomalyEvaluation(
            status="TELEMETRY_UNAVAILABLE",
            anomalous=False,
            observed_value=None,
            baseline_mean=None,
            sample_count=0,
            reason="Telemetry provider unavailable; missing data is never treated as healthy.",
        )

    if len(samples) < min_samples:
        return AnomalyEvaluation(
            status="INSUFFICIENT_DATA",
            anomalous=False,
            observed_value=samples[-1] if samples else None,
            baseline_mean=statistics.fmean(samples) if samples else None,
            sample_count=len(samples),
            reason=f"Collected {len(samples)} sample(s), fewer than min_samples={min_samples}.",
        )

    latest = samples[-1]
    mean_val = statistics.fmean(samples)
    tail = samples[-consecutive_required:]
    consecutive_hit = len(tail) >= consecutive_required and all(
        _compare(v, comparison, threshold) for v in tail
    )

    if consecutive_hit:
        return AnomalyEvaluation(
            status="ANOMALY",
            anomalous=True,
            observed_value=latest,
            baseline_mean=mean_val,
            sample_count=len(samples),
            reason=(
                f"Observed {latest:.4f} ({comparison} {threshold:.4f}) across "
                f"{consecutive_required} consecutive sample(s)."
            ),
        )

    return AnomalyEvaluation(
        status="NORMAL",
        anomalous=False,
        observed_value=latest,
        baseline_mean=mean_val,
        sample_count=len(samples),
        reason=f"Latest value {latest:.4f} within threshold ({comparison} {threshold:.4f}).",
    )
