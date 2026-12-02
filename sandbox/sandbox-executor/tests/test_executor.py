"""Unit and security tests for Sandbox Executor."""

from fastapi.testclient import TestClient

from app.load_generator import MAX_CONCURRENCY, MAX_DURATION_SECONDS, MAX_RPS, create_load_test_run
from app.main import app
from app.scenarios import SCENARIO_REGISTRY


def test_scenario_registry_and_no_ground_truth() -> None:
    """All 5 scenarios are registered and public catalog omits ground truth."""
    assert set(SCENARIO_REGISTRY.keys()) == {"INC-001", "INC-002", "INC-003", "INC-004", "INC-005"}
    client = TestClient(app)
    resp = client.get("/scenarios", headers={"X-Sandbox-Token": "CHANGE_ME_SANDBOX_TOKEN"})
    # When INTERNAL_SANDBOX_TOKEN env is unset, _verify_internal_token fails closed with 403
    assert resp.status_code == 403


def test_executor_rejects_unauthenticated_and_arbitrary_actions(monkeypatch) -> None:
    """Executor fails closed on missing token or non-allowlisted actions."""
    monkeypatch.setenv("INTERNAL_SANDBOX_TOKEN", "test-sandbox-token")
    client = TestClient(app)

    unauth = client.post(
        "/execute",
        json={
            "action": "sandbox_health_check",
            "target_id": "orders-api-sandbox",
            "plan_hash": "a" * 32,
            "idempotency_key": "idem-12345678",
            "approval_id": "app-1",
        },
    )
    assert unauth.status_code == 403

    invalid_action = client.post(
        "/execute",
        headers={"X-Sandbox-Token": "test-sandbox-token"},
        json={
            "action": "run_shell_command",
            "target_id": "rm -rf /",
            "plan_hash": "a" * 32,
            "idempotency_key": "idem-12345678",
            "approval_id": "app-1",
        },
    )
    assert invalid_action.status_code == 422

    scenarios_resp = client.get("/scenarios", headers={"X-Sandbox-Token": "test-sandbox-token"})
    assert scenarios_resp.status_code == 200
    for item in scenarios_resp.json():
        assert "ground_truth" not in item
        assert "ground_truth_root_cause" not in item


def test_load_generator_enforces_bounds() -> None:
    """Load generator clamps concurrency, RPS, and duration to safe limits."""
    run = create_load_test_run(
        target="customer_orders",
        concurrency=999,
        rps=9999,
        duration_seconds=9999,
        timeout_seconds=100.0,
    )
    assert run.concurrency == MAX_CONCURRENCY
    assert run.rps == MAX_RPS
    assert run.duration_seconds == MAX_DURATION_SECONDS
    assert run.timeout_seconds == 15.0
