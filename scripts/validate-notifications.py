"""Deterministic validation for Phase 13 Notification Center contracts."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.notifications.contracts import NotificationListResponse  # noqa: E402


def main() -> int:
    res = NotificationListResponse(items=[], unread_count=0)
    assert res.unread_count == 0
    print("validate-notifications: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
