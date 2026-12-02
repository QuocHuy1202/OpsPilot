"""Unified Phase 13 deterministic validation runner."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    for script in (
        "validate-adaptive-reasoning.py",
        "validate-assistant.py",
        "validate-monitoring.py",
        "validate-scheduler.py",
        "validate-notifications.py",
    ):
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=False)
        if proc.returncode != 0:
            return proc.returncode
    print("validate-phase13: ALL DETERMINISTIC CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
