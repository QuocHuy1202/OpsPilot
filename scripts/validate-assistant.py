"""Deterministic validation for Phase 13 Conversational Assistant."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.assistant.intent_router import classify_intent  # noqa: E402
from app.assistant.workflow_router import select_workflow  # noqa: E402


def main() -> int:
    r1 = classify_intent(
        message="Check health of orders-api-sandbox", has_active_investigation=False
    )
    assert r1.intent == "SERVICE_HEALTH_CHECK"
    assert select_workflow(r1.intent) == "READ_ONLY_TOOL"

    r2 = classify_intent(
        message="Investigate why orders-api-sandbox is slow", has_active_investigation=False
    )
    assert r2.intent == "INCIDENT_INVESTIGATION"
    assert select_workflow(r2.intent) == "LANGGRAPH_INVESTIGATION"
    print("validate-assistant: PASSED (deterministic router)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
