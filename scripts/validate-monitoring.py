"""Deterministic validation for Phase 13 Proactive Monitoring & Anomaly Detection."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.monitoring.anomaly_detection import evaluate_samples  # noqa: E402


def main() -> int:
    assert (
        evaluate_samples(
            samples=[], comparison="gt", threshold=0.05, telemetry_available=False
        ).status
        == "TELEMETRY_UNAVAILABLE"
    )
    assert (
        evaluate_samples(samples=[0.01, 0.12, 0.15], comparison="gt", threshold=0.05).anomalous
        is True
    )
    print("validate-monitoring: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
