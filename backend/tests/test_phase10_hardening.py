"""Phase 10 production config validation, health probes, and rate-limiter tests."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.main import create_app


def test_production_config_fails_closed_on_insecure_defaults() -> None:
    """Staging/production must reject placeholder secrets and unsafe mutation flags."""
    insecure = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="CHANGE_ME_DEV_ONLY_UNSAFE_SECRET_KEY_32B",
    )
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        insecure.validate_production_safety()

    unsafe_mutation = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="A_VERY_STRONG_PRODUCTION_JWT_SIGNING_KEY_123456",
        webhook_signing_secret="prod-webhook-secret-999",
        internal_sandbox_token="prod-sandbox-token-999",
        database_url="postgresql+asyncpg://opspilot:StrongProdPass!@postgres:5432/opspilot",
        cors_origins="https://opspilot.example.com",
        allow_production_mutations=True,
    )
    with pytest.raises(ValueError, match="ALLOW_PRODUCTION_MUTATIONS"):
        unsafe_mutation.validate_production_safety()

    safe = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="A_VERY_STRONG_PRODUCTION_JWT_SIGNING_KEY_123456",
        webhook_signing_secret="prod-webhook-secret-999",
        internal_sandbox_token="prod-sandbox-token-999",
        database_url="postgresql+asyncpg://opspilot:StrongProdPass!@postgres:5432/opspilot",
        cors_origins="https://opspilot.example.com",
        dev_seed_investigator_password="",
        dev_seed_approver_password="",
    )
    safe.validate_production_safety()


def test_rate_limiter_enforces_429_and_retry_after() -> None:
    """Sliding-window rate limiter raises HTTP 429 with Retry-After when limit is exceeded."""
    limiter = RateLimiter()
    limiter.check(scope="login", key="127.0.0.1", limit=2, window_seconds=60)
    limiter.check(scope="login", key="127.0.0.1", limit=2, window_seconds=60)
    with pytest.raises(HTTPException) as exc:
        limiter.check(scope="login", key="127.0.0.1", limit=2, window_seconds=60)
    assert exc.value.status_code == 429
    assert "Retry-After" in (exc.value.headers or {})


def test_liveness_probe_endpoint() -> None:
    """Both /health and /health/live return 200 OK."""
    client = TestClient(create_app())
    for path in ("/health", "/health/live"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
