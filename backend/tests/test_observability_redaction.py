"""Observability, Prometheus metrics, and redaction tests."""

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redaction import redact_dict, redact_text
from app.db.models import Incident, Organization, Project, Role, User, Workspace
from app.services.observability_service import record_agent_run, record_tool_call


def test_redaction_strips_secrets() -> None:
    """Sensitive keys and token patterns are redacted."""
    raw = "Authorization: Bearer abc.def.ghi sk-1234567890abcdef postgres://user:secretpass@db:5432"
    cleaned = redact_text(raw)
    assert "abc.def.ghi" not in cleaned
    assert "sk-1234567890abcdef" not in cleaned
    assert "secretpass" not in cleaned

    nested = redact_dict({"api_key": "sk-secret", "nested": {"password": "pw", "ok": "value"}})
    assert nested["api_key"] == "[REDACTED]"
    assert nested["nested"]["password"] == "[REDACTED]"
    assert nested["nested"]["ok"] == "value"


async def test_metrics_endpoint_exposes_prometheus(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """GET /metrics exposes Prometheus counters and histograms."""
    client, _ = seeded_client
    await client.get("/health")
    resp = await client.get("/metrics")
    assert resp.status_code == 200
    assert "opspilot_http_requests_total" in resp.text
    assert "opspilot_http_request_duration_seconds" in resp.text


async def test_persisted_tool_call_is_redacted(db_session: AsyncSession) -> None:
    """Tool calls persisted to DB redact sensitive argument values."""
    role = Role(name="investigator", description="inv")
    org = Organization(name="Org", slug="org")
    user = User(email="u@test.local", full_name="U", password_hash="hash")
    db_session.add_all([role, org, user])
    await db_session.flush()

    ws = Workspace(organization_id=org.id, name="WS", slug="ws")
    db_session.add(ws)
    await db_session.flush()

    proj = Project(workspace_id=ws.id, owner_id=user.id, name="Proj")
    db_session.add(proj)
    await db_session.flush()

    inc = Incident(workspace_id=ws.id, project_id=proj.id, title="Test")
    db_session.add(inc)
    await db_session.flush()

    run = await record_agent_run(
        db_session,
        workspace_id=ws.id,
        incident_id=inc.id,
        initiated_by=user.id,
        model="gpt-4o-mini",
        trace_id=uuid4().hex,
    )
    call = await record_tool_call(
        db_session,
        run_id=run.id,
        tool_name="get_logs",
        args={"service": "orders-api", "api_key": "sk-must-not-leak"},
        status="ok",
        duration_ms=42,
    )
    assert call.args_redacted["api_key"] == "[REDACTED]"
    assert call.args_redacted["service"] == "orders-api"
