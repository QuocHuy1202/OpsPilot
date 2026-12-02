"""Phase 7 recovery attribution quality gate & Phase 8 dashboard API tests."""

from datetime import UTC, datetime
from uuid import uuid4

from httpx import AsyncClient

from app.agent.verification.assessment import assess_recovery
from app.agent.verification.contracts import (
    RecurrenceAssessment,
    RegressionAssessment,
    VerificationCriterion,
    WorkloadComparability,
)
from app.memory.extraction import extract_memories_from_outcome


def _passing_criteria() -> list[VerificationCriterion]:
    return [
        VerificationCriterion(
            criterion_id="c1",
            criterion_type="ERROR_RATE",
            description="Error rate <= 0.02",
            required_observation="metrics",
            operator="lte",
            threshold=0.02,
            result="PASS",
            actual_value=0.0,
        )
    ]


def test_blocked_remediation_cannot_claim_agent_remediated() -> None:
    """Blocked or evaluator-cleanup recovery must never be attributed to AGENT_REMEDIATED."""
    comp = WorkloadComparability(
        comparable=True, baseline_request_count=100, post_request_count=100
    )
    reg = RegressionAssessment(classification="NO_OBSERVED_REGRESSION")
    rec = RecurrenceAssessment(recurrence_detected=False, recurrence_type="NONE")

    res_blocked = assess_recovery(
        remediation_report={"eligibility": {"status": "BLOCKED"}, "execution": None},
        criteria_results=_passing_criteria(),
        comparability=comp,
        regression=reg,
        recurrence=rec,
        stable_windows_passed=2,
        required_stable_windows=2,
    )
    assert res_blocked.classification == "VERIFICATION_BLOCKED"
    assert res_blocked.recovery_attribution == "EXTERNAL_RECOVERY"

    res_cleanup = assess_recovery(
        remediation_report={
            "eligibility": {"status": "ELIGIBLE"},
            "execution": {
                "status": "SUCCEEDED",
                "evaluator_cleanup": True,
                "post_check": {"postconditions_met": True},
            },
        },
        criteria_results=_passing_criteria(),
        comparability=comp,
        regression=reg,
        recurrence=rec,
        stable_windows_passed=2,
        required_stable_windows=2,
    )
    assert res_cleanup.recovery_attribution == "EVALUATOR_CLEANUP"

    res_agent = assess_recovery(
        remediation_report={
            "eligibility": {"status": "ELIGIBLE"},
            "execution": {"status": "SUCCEEDED", "post_check": {"postconditions_met": True}},
        },
        criteria_results=_passing_criteria(),
        comparability=comp,
        regression=reg,
        recurrence=rec,
        stable_windows_passed=2,
        required_stable_windows=2,
    )
    assert res_agent.classification == "VERIFIED_RECOVERED"
    assert res_agent.recovery_attribution == "AGENT_REMEDIATED"


def test_evaluator_cleanup_cannot_promote_verified_memory() -> None:
    """Memories from EVALUATOR_CLEANUP or unexecuted remediation must not become VERIFIED."""
    records = extract_memories_from_outcome(
        workspace_id=str(uuid4()),
        project_id=str(uuid4()),
        incident={"id": str(uuid4()), "title": "Incident cleanup test"},
        investigation={"id": str(uuid4())},
        rca_report={
            "report_id": "rca-1",
            "rca_status": "COMPLETED",
            "executive_summary": "Root cause found",
            "selected_root_causes": [{"title": "DB pool exhaustion"}],
            "supporting_evidence": [{"evidence_id": "ev-1"}],
        },
        remediation_report={"eligibility": {"status": "BLOCKED"}, "execution": None},
        verification_report={
            "run_id": "ver-1",
            "recovery": {
                "classification": "VERIFIED_RECOVERED",
                "recovery_attribution": "EVALUATOR_CLEANUP",
            },
        },
    )
    assert len(records) == 1  # Only EPISODIC retained; SEMANTIC and PROCEDURAL rejected
    assert records[0].memory_type == "EPISODIC"
    assert records[0].status == "UNVERIFIED"
    assert records[0].outcome_label != "VERIFIED_SUCCESS"


async def test_phase8_dashboard_endpoints_and_rbac(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Dashboard overview, agents, services, usage, search, approvals, and observability enforce workspace RBAC."""
    client, ctx = seeded_client
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": ctx["investigator_email"], "password": ctx["investigator_password"]},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws_id = login_resp.json()["user"]["workspaces"][0]["workspace_id"]

    overview = await client.get(
        f"/api/v1/workspaces/{ws_id}/dashboard/overview?window=7d", headers=headers
    )
    assert overview.status_code == 200
    ov_data = overview.json()
    assert "agent_remediated_recoveries" in ov_data["counts"]
    assert "blocked_remediations" in ov_data["counts"]

    agents = await client.get(f"/api/v1/workspaces/{ws_id}/dashboard/agents", headers=headers)
    assert agents.status_code == 200
    assert len(agents.json()) == 10

    services = await client.get(f"/api/v1/workspaces/{ws_id}/dashboard/services", headers=headers)
    assert services.status_code == 200
    assert "services" in services.json()

    usage = await client.get(f"/api/v1/workspaces/{ws_id}/dashboard/usage", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["cost_tracking_status"] in (
        "UNAVAILABLE_NO_LLM_KEY",
        "DETERMINISTIC_TEST_ONLY",
        "TRACKED_LITELLM",
    )

    search = await client.get(
        f"/api/v1/workspaces/{ws_id}/dashboard/search?q=metrics", headers=headers
    )
    assert search.status_code == 200
    assert any(t["name"] == "get_service_metrics" for t in search.json()["tools"])

    approvals = await client.get(
        f"/api/v1/workspaces/{ws_id}/remediation/approvals", headers=headers
    )
    assert approvals.status_code == 200
    assert isinstance(approvals.json(), list)

    obs = await client.get(f"/api/v1/workspaces/{ws_id}/observability/summary", headers=headers)
    assert obs.status_code == 200
    assert "audit_logs" in obs.json()

    # Cross-workspace isolation must fail closed
    other_ws = str(uuid4())
    forbidden = await client.get(
        f"/api/v1/workspaces/{other_ws}/dashboard/overview", headers=headers
    )
    assert forbidden.status_code in (403, 404)
    assert datetime.now(UTC) is not None
