"""Smoke tests for backend health endpoint and default security policy."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_endpoints() -> None:
    """Both /health and /api/v1/health return 200 OK with X-Request-ID."""
    client = TestClient(create_app())

    for path in ("/health", "/api/v1/health"):
        response = client.get(path)
        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ok"
        assert payload["service"] == "opspilot-api"
        assert "X-Request-ID" in response.headers


def test_security_policy_defaults() -> None:
    """Safety and approval flags must fail closed by default."""
    settings = Settings(_env_file=None)
    assert settings.allow_self_approval is False
    assert settings.require_approval_for_mutations is True
    assert settings.allow_production_mutations is False
    assert settings.max_tool_calls == 15
    assert settings.max_iterations == 8
    assert settings.investigation_timeout_seconds == 120
