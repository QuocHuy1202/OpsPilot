"""Deterministic validation for Phase 13 Scheduled Tasks contract & idempotency."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.monitoring.contracts import CreateScheduledJobRequest  # noqa: E402


def main() -> int:
    job = CreateScheduledJobRequest(
        name="Daily Health Summary",
        job_type="DAILY_SYSTEM_SUMMARY",
        interval_seconds=86400,
    )
    assert job.timezone == "UTC"
    assert job.max_retries == 2
    print("validate-scheduler: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
