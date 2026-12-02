"""Unit tests for Phase 5 RCA contracts, lifecycle, scoring, temporal, and causal graph."""

from datetime import UTC, datetime, timedelta

import pytest

from app.agent.budget import BudgetManager
from app.agent.rca.causal_graph import validate_causal_graph
from app.agent.rca.contracts import (
    CausalEdge,
    CausalGraph,
    CausalNode,
    Contradiction,
    FollowUpInvestigationRequest,
    Hypothesis,
    HypothesisEvidence,
)
from app.agent.rca.evidence_assessment import assess_evidence_quality, validate_hypothesis_evidence
from app.agent.rca.hypothesis import merge_and_deduplicate_hypotheses
from app.agent.rca.policies import (
    InvalidHypothesisTransitionError,
    transition_hypothesis_status,
    validate_follow_up_request,
)
from app.agent.rca.scoring import assess_confidence, score_hypothesis
from app.agent.rca.temporal_analysis import build_incident_timeline
from app.agent.registry import get_agent_registry


def test_hypothesis_lifecycle_transitions_and_deduplication() -> None:
    """Valid transitions succeed, invalid fail, and duplicate fingerprints merge revisions."""
    assert transition_hypothesis_status("PROPOSED", "SUPPORTED") == "SUPPORTED"
    with pytest.raises(InvalidHypothesisTransitionError):
        transition_hypothesis_status("CONTRADICTED", "SELECTED")

    h1 = Hypothesis(
        hypothesis_id="h1",
        title="Missing index",
        description="Seq scan on orders",
        category="database",
        affected_service="orders-api",
        affected_resource="orders",
        proposed_cause="Missing index on customer_id",
        supporting_evidence_ids=["ev_1"],
        status="PROPOSED",
    )
    h2 = h1.model_copy(
        update={
            "hypothesis_id": "h2",
            "supporting_evidence_ids": ["ev_2"],
            "status": "SUPPORTED",
            "support_score": 78.0,
        }
    )
    merged, revs = merge_and_deduplicate_hypotheses(existing=[h1], incoming=[h2])
    assert len(merged) == 1
    assert merged[0].revision == 2
    assert set(merged[0].supporting_evidence_ids) == {"ev_1", "ev_2"}
    assert len(revs) == 1


def test_evidence_quality_correlated_sources_and_fabricated_rejection() -> None:
    """Correlated Prometheus records share independence group and unknown IDs are rejected."""
    now = datetime.now(UTC)
    records = [
        {
            "evidence_id": "ev_prom_1",
            "source_type": "metrics",
            "source_service": "orders-api",
            "collected_at": now.isoformat(),
            "source_ref": "prometheus:up",
            "completeness": "complete",
            "observation": {"p95": 1.2},
        },
        {
            "evidence_id": "ev_prom_2",
            "source_type": "metrics",
            "source_service": "orders-api",
            "collected_at": now.isoformat(),
            "source_ref": "prometheus:latency",
            "completeness": "partial",
            "observation": {"truncated": True},
        },
        {
            "evidence_id": "ev_err_1",
            "source_type": "logging",
            "source_service": "orders-api",
            "collected_at": now.isoformat(),
            "source_ref": "logs:err",
            "completeness": "complete",
            "observation": {"status": "EXECUTION_ERROR", "tool_error": True},
        },
    ]
    qa = assess_evidence_quality(records, reference_time=now)
    qmap = {q.evidence_id: q for q in qa}
    assert qmap["ev_prom_1"].independence_group == qmap["ev_prom_2"].independence_group
    assert qmap["ev_prom_1"].source_independence == 0.5
    assert qmap["ev_prom_2"].truncated is True

    links = [
        HypothesisEvidence(
            evidence_id="ev_prom_1",
            hypothesis_id="h1",
            relationship="SUPPORTS",
            relevant_observation="High p95",
        ),
        HypothesisEvidence(
            evidence_id="ev_fabricated",
            hypothesis_id="h1",
            relationship="SUPPORTS",
            relevant_observation="Fake",
        ),
        HypothesisEvidence(
            evidence_id="ev_err_1",
            hypothesis_id="h1",
            relationship="SUPPORTS",
            relevant_observation="Tool crashed",
        ),
    ]
    valid, rejected = validate_hypothesis_evidence(
        links=links, evidence_records=records, quality_map=qmap
    )
    assert len(valid) == 2
    assert any("ev_fabricated" in r for r in rejected)
    assert valid[1].relationship == "UNAVAILABLE"


def test_scoring_confidence_temporal_and_causal_graph() -> None:
    """High score alone does not grant HIGH confidence; self-loops and cycles are caught."""
    now = datetime.now(UTC)
    records = [
        {
            "evidence_id": "ev_m1",
            "source_type": "metrics",
            "source_service": "orders-api",
            "collected_at": now.isoformat(),
            "source_ref": "prometheus:lat",
            "completeness": "complete",
            "observation": {"timestamp": (now - timedelta(minutes=2)).isoformat()},
        }
    ]
    qmap = {q.evidence_id: q for q in assess_evidence_quality(records, reference_time=now)}
    h = Hypothesis(
        hypothesis_id="h1",
        title="Single-source hypothesis",
        description="Only one metric group",
        proposed_cause="CPU contention",
        supporting_evidence_ids=["ev_m1"],
        causal_explanation="CPU contention slows responses.",
    )
    links = [
        HypothesisEvidence(
            evidence_id="ev_m1",
            hypothesis_id="h1",
            relationship="SUPPORTS",
            relevant_observation="CPU high",
            relevance_score=0.95,
        )
    ]
    sc = score_hypothesis(hypothesis=h, evidence_links=links, quality_map=qmap)
    assert sc.is_calibrated_probability is False
    assert sc.independent_corroboration_count == 1

    conf = assess_confidence(
        top_hypothesis=h,
        top_score=sc,
        competing_hypotheses=[h],
        contradictions=[
            Contradiction(
                contradiction_id="c1",
                description="Conflicting latency trace",
                severity="CRITICAL",
                resolved=False,
            )
        ],
        evidence_count=1,
    )
    assert conf.confidence_level != "HIGH"
    assert conf.unresolved_critical_contradictions == 1

    timeline, _ = build_incident_timeline(
        incident_context={"opened_at": (now - timedelta(minutes=5)).isoformat(), "title": "Spike"},
        evidence_records=records,
    )
    assert len(timeline) == 2
    assert timeline[0].timestamp_utc <= timeline[1].timestamp_utc

    bad_graph = CausalGraph(
        nodes=[
            CausalNode(
                node_id="n1", node_type="ROOT_CAUSE", title="Node A", evidence_refs=["ev_m1"]
            )
        ],
        edges=[
            CausalEdge(
                source_node_id="n1",
                target_node_id="n1",
                relationship_type="CAUSES",
                evidence_refs=["ev_m1"],
            )
        ],
    )
    checked = validate_causal_graph(bad_graph, valid_evidence_ids={"ev_m1"})
    assert any("Self-reference" in e for e in checked.validation_errors)


def test_follow_up_request_validation_rejects_ground_truth_and_unknown_agent() -> None:
    """Follow-up validation blocks scenario IDs, unknown agents, and exhausted budgets."""
    registry = get_agent_registry()
    budget = BudgetManager.from_settings()

    bad_gt = FollowUpInvestigationRequest(
        request_id="fu1",
        related_hypothesis_id="h1",
        requested_agent_id="log_agent",
        investigation_objective="Check INC-002 expected_root_cause",
        missing_evidence_description="Need ground truth",
    )
    ok, _ = validate_follow_up_request(
        req=bad_gt, registry=registry, budget=budget, existing_objectives=set()
    )
    assert ok is False

    bad_agent = FollowUpInvestigationRequest(
        request_id="fu2",
        related_hypothesis_id="h1",
        requested_agent_id="nonexistent_agent",
        investigation_objective="Check logs",
        missing_evidence_description="Missing logs",
    )
    ok2, _ = validate_follow_up_request(
        req=bad_agent, registry=registry, budget=budget, existing_objectives=set()
    )
    assert ok2 is False
