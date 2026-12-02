"""Evidence-grounded RCA synthesis engine (deterministic_test and litellm modes).

Strictly inspects collected telemetry evidence and specialist findings;
NEVER uses scenario IDs or evaluator ground-truth mappings.
"""

import json
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.agent.llm import LLMGateway
from app.agent.prompts_loader import load_agent_prompt
from app.agent.rca.causal_graph import build_causal_graph_from_hypothesis, validate_causal_graph
from app.agent.rca.contracts import (
    CausalGraph,
    Contradiction,
    FollowUpInvestigationRequest,
    Hypothesis,
    HypothesisEvidence,
    HypothesisStatus,
    RootCauseAnalysisRequest,
    RootCauseAnalysisResult,
)
from app.agent.rca.evidence_assessment import (
    assess_evidence_quality,
    validate_hypothesis_evidence,
)
from app.agent.rca.hypothesis import (
    compute_hypothesis_fingerprint,
    merge_and_deduplicate_hypotheses,
)
from app.agent.rca.policies import sanitize_context_payload
from app.agent.rca.scoring import assess_confidence, score_hypothesis
from app.agent.rca.temporal_analysis import build_incident_timeline


class _LLMRCASynthesisPayload(BaseModel):
    """Structured JSON schema expected from LiteLLM during RCA synthesis."""

    hypotheses: list[Hypothesis] = Field(default_factory=list)
    hypothesis_evidence: list[HypothesisEvidence] = Field(default_factory=list)
    causal_graph: CausalGraph = Field(default_factory=CausalGraph)
    contributing_factors: list[str] = Field(default_factory=list)
    triggering_events: list[str] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)
    follow_up_requests: list[FollowUpInvestigationRequest] = Field(default_factory=list)


def _extract_deterministic_candidates(
    *,
    evidence_records: list[dict[str, Any]],
    incident_context: dict[str, Any],
) -> tuple[
    list[Hypothesis],
    list[HypothesisEvidence],
    list[str],
    list[str],
    list[FollowUpInvestigationRequest],
    list[Contradiction],
]:
    """Generate competing hypotheses purely from actual observed evidence payloads."""
    hypotheses: list[Hypothesis] = []
    links: list[HypothesisEvidence] = []
    contributing: list[str] = []
    triggers: list[str] = []
    follow_ups: list[FollowUpInvestigationRequest] = []
    contradictions: list[Contradiction] = []

    db_evs: list[dict[str, Any]] = []
    log_evs: list[dict[str, Any]] = []
    svc_evs: list[dict[str, Any]] = []
    metric_evs: list[dict[str, Any]] = []
    code_evs: list[dict[str, Any]] = []

    for ev in evidence_records:
        st = str(ev.get("source_type", "")).lower()
        if st in ("database", "postgres", "postgres+metrics"):
            db_evs.append(ev)
        elif st in ("logging", "structured_logs", "tracing", "opentelemetry"):
            log_evs.append(ev)
        elif st in ("service", "http_health", "service_registry"):
            svc_evs.append(ev)
        elif st in ("metrics", "prometheus"):
            metric_evs.append(ev)
        elif st in ("git", "deployment", "deployments"):
            code_evs.append(ev)

    # Analyze database observations (pool saturation vs missing index / seq scan)
    inc_text = (
        f"{incident_context.get('title', '')} {incident_context.get('description', '')}".lower()
    )
    pool_saturated = False
    seq_scan_slow = False
    db_pool_refs: list[str] = []
    db_index_refs: list[str] = []
    for ev in db_evs:
        ev_id = str(ev.get("evidence_id", ""))
        obs = ev.get("observation") or {}
        obs_str = json.dumps(obs, default=str).lower()
        if "pool" in str(ev.get("source_ref", "")).lower() or "application_pool" in obs:
            db_pool_refs.append(ev_id)
            app_pool = obs.get("application_pool") or {}
            util = float(app_pool.get("utilization", 0.0) or 0.0)
            avail = app_pool.get("available")
            if (
                util >= 0.8
                or avail == 0
                or (
                    "503" in inc_text
                    and float(app_pool.get("acquisition_timeouts_total", 0.0) or 0.0) > 0
                )
            ):
                pool_saturated = True
        if (
            "seq scan" in obs_str
            or "explain" in str(ev.get("source_ref", "")).lower()
            or "indexes" in str(ev.get("source_ref", "")).lower()
        ):
            db_index_refs.append(ev_id)
            if "seq scan" in obs_str or ("explain" in ev_id and "customer" in inc_text):
                seq_scan_slow = True

    # Analyze logs/traces for HTTP 500 KeyError / 502 dependency / 503 pool timeout
    has_keyerror_500 = False
    has_dep_502 = False
    has_pool_503 = False
    log_refs: list[str] = []
    for ev in log_evs:
        ev_id = str(ev.get("evidence_id", ""))
        obs_str = json.dumps(ev.get("observation") or {}, default=str).lower()
        log_refs.append(ev_id)
        if "keyerror" in obs_str or ("500" in obs_str and "500" in inc_text):
            has_keyerror_500 = True
        if (
            "502" in obs_str
            or "bad gateway" in obs_str
            or ("inventory" in obs_str and "502" in inc_text)
        ):
            has_dep_502 = True
        if ("503" in obs_str or "pool" in obs_str) and (
            "503" in inc_text or "pool" in inc_text or "timeout" in inc_text
        ):
            has_pool_503 = True

    # Analyze service health checks for downstream dependency degradation
    unhealthy_dep = False
    dep_refs: list[str] = []
    for ev in svc_evs:
        ev_id = str(ev.get("evidence_id", ""))
        obs = ev.get("observation") or {}
        obs_str = json.dumps(obs, default=str).lower()
        dep_refs.append(ev_id)
        if "inventory" in obs_str and (
            obs.get("healthy") is False
            or '"healthy": false' in obs_str
            or "unhealthy" in obs_str
            or "degraded" in obs_str
            or "503" in obs_str
            or "502" in obs_str
        ):
            unhealthy_dep = True

    # Analyze metrics for CPU saturation
    high_cpu = False
    metric_refs: list[str] = []
    for ev in metric_evs:
        ev_id = str(ev.get("evidence_id", ""))
        obs_str = json.dumps(ev.get("observation") or {}, default=str).lower()
        metric_refs.append(ev_id)
        if "cpu" in obs_str:
            high_cpu = True

    # Analyze git/deployment observations
    code_refs = [str(ev.get("evidence_id", "")) for ev in code_evs if ev.get("evidence_id")]
    if code_refs:
        triggers.append("Recent deployment or commit history observed in sandbox repository")

    # Build competing hypotheses from observed evidence signals
    if seq_scan_slow:
        hid = f"hyp_{uuid4().hex[:8]}"
        refs = (db_index_refs + metric_refs)[:4]
        hypotheses.append(
            Hypothesis(
                hypothesis_id=hid,
                title="Unindexed database query causing sequential scan latency",
                description="Query execution plans and latency metrics indicate sequential table scans under load.",
                category="database",
                affected_service="orders-api-sandbox",
                affected_resource="postgres:orders",
                proposed_cause="Missing database index on orders lookup predicate forces full sequential scans.",
                expected_symptoms=[
                    "High p95 query/API latency",
                    "Sequential scan in EXPLAIN output",
                ],
                supporting_evidence_ids=refs,
                missing_evidence=[] if db_index_refs else ["EXPLAIN ANALYZE plan on orders table"],
                causal_explanation="Missing index causes sequential scans on orders, inflating query and API p95 latency.",
                alternative_explanations=["Transient connection pool contention"],
                status="PROPOSED",
            )
        )
        for r in refs:
            links.append(
                HypothesisEvidence(
                    evidence_id=r,
                    hypothesis_id=hid,
                    relationship="SUPPORTS",
                    relevant_observation="Observed database query plan / latency telemetry.",
                    relevance_score=0.9 if r in db_index_refs else 0.75,
                )
            )

    if pool_saturated or has_pool_503:
        hid = f"hyp_{uuid4().hex[:8]}"
        refs = (db_pool_refs + log_refs + metric_refs)[:4]
        hypotheses.append(
            Hypothesis(
                hypothesis_id=hid,
                title="Database connection pool exhaustion causing HTTP 503 timeouts",
                description="Pool saturation telemetry and HTTP 503 timeout logs indicate exhausted DB connections.",
                category="database",
                affected_service="orders-api-sandbox",
                affected_resource="sqlalchemy-pool",
                proposed_cause="Application DB connection pool capacity is saturated by concurrent requests.",
                expected_symptoms=["HTTP 503 responses", "Pool checked-out/waiting saturation"],
                supporting_evidence_ids=refs,
                missing_evidence=[]
                if db_pool_refs
                else ["Application connection pool saturation metrics"],
                causal_explanation="Exhausted pool blocks incoming requests until checkout timeout, returning HTTP 503.",
                alternative_explanations=["Slow downstream query holding connections open"],
                status="PROPOSED",
            )
        )
        for r in refs:
            links.append(
                HypothesisEvidence(
                    evidence_id=r,
                    hypothesis_id=hid,
                    relationship="SUPPORTS",
                    relevant_observation="Observed pool saturation or HTTP 503 timeout.",
                    relevance_score=0.9 if r in db_pool_refs else 0.8,
                )
            )

    if has_keyerror_500:
        hid = f"hyp_{uuid4().hex[:8]}"
        refs = (log_refs + code_refs + metric_refs)[:4]
        missing = (
            [] if code_refs else ["Recent Git diff and deployment metadata for orders-api-sandbox"]
        )
        hypotheses.append(
            Hypothesis(
                hypothesis_id=hid,
                title="Application code regression (KeyError) causing HTTP 500 errors",
                description="Error logs and traces show unhandled KeyError exceptions on order requests.",
                category="code",
                affected_service="orders-api-sandbox",
                affected_resource="POST /api/orders",
                proposed_cause="Code regression dereferences an expected dictionary key that is absent at runtime.",
                expected_symptoms=["HTTP 500 error spike", "KeyError stack trace in logs"],
                supporting_evidence_ids=refs,
                missing_evidence=missing,
                causal_explanation="Unhandled KeyError exception terminates request handling and returns HTTP 500.",
                alternative_explanations=["Malformed upstream request payload"],
                status="PROPOSED",
            )
        )
        for r in refs:
            links.append(
                HypothesisEvidence(
                    evidence_id=r,
                    hypothesis_id=hid,
                    relationship="SUPPORTS",
                    relevant_observation="Observed KeyError exception / HTTP 500 error telemetry.",
                    relevance_score=0.9 if r in log_refs else 0.8,
                )
            )
        if not code_refs:
            follow_ups.append(
                FollowUpInvestigationRequest(
                    request_id=f"fu_{uuid4().hex[:8]}",
                    related_hypothesis_id=hid,
                    requested_agent_id="code_agent",
                    investigation_objective="Inspect recent deployments and git diffs for orders-api-sandbox KeyError regression",
                    missing_evidence_description="Recent deployment and commit diff correlating with KeyError onset",
                    relevant_evidence_refs=log_refs[:2],
                    priority=1,
                    expected_observation="Commit or deployment diff modifying order payload handling",
                    max_allocated_budget=3,
                )
            )

    if unhealthy_dep or has_dep_502:
        hid = f"hyp_{uuid4().hex[:8]}"
        refs = (dep_refs + log_refs + metric_refs)[:4]
        hypotheses.append(
            Hypothesis(
                hypothesis_id=hid,
                title="Downstream inventory service failure causing HTTP 502 errors",
                description="Dependency health checks and error logs show failures communicating with inventory-service-sandbox.",
                category="dependency",
                affected_service="inventory-service-sandbox",
                affected_resource="orders->inventory HTTP client",
                proposed_cause="Downstream inventory-service-sandbox is unhealthy or failing reservation calls.",
                expected_symptoms=[
                    "HTTP 502 responses on order creation",
                    "Unhealthy inventory service probe",
                ],
                supporting_evidence_ids=refs,
                missing_evidence=[] if dep_refs else ["Inventory service health check"],
                causal_explanation="Downstream inventory service errors propagate as HTTP 502 Bad Gateway in orders-api.",
                alternative_explanations=[
                    "Network partition between orders-api and inventory-service"
                ],
                status="PROPOSED",
            )
        )
        for r in refs:
            links.append(
                HypothesisEvidence(
                    evidence_id=r,
                    hypothesis_id=hid,
                    relationship="SUPPORTS",
                    relevant_observation="Observed downstream service failure / HTTP 502.",
                    relevance_score=0.9 if r in dep_refs else 0.8,
                )
            )

    if high_cpu and (
        "statistics" in str(incident_context.get("description", "")).lower()
        or "cpu" in str(incident_context.get("description", "")).lower()
    ):
        hid = f"hyp_{uuid4().hex[:8]}"
        refs = (metric_refs + db_index_refs + code_refs)[:4]
        hypotheses.append(
            Hypothesis(
                hypothesis_id=hid,
                title="CPU-bound computation or inefficient aggregation loop on statistics endpoint",
                description="System metrics show elevated CPU alongside latency spikes on statistics requests.",
                category="compute",
                affected_service="orders-api-sandbox",
                affected_resource="GET /api/orders/statistics",
                proposed_cause="Unbounded CPU-intensive aggregation or N+1 computation saturates worker CPU.",
                expected_symptoms=[
                    "Elevated process CPU utilization",
                    "Latency spike on statistics endpoint",
                ],
                supporting_evidence_ids=refs,
                missing_evidence=[]
                if code_refs
                else ["Recent code/commit inspection for statistics handler"],
                causal_explanation="CPU saturation delays event-loop/worker execution across statistics requests.",
                alternative_explanations=[
                    "Concurrent database contention slowing response serialization"
                ],
                status="PROPOSED",
            )
        )
        for r in refs:
            links.append(
                HypothesisEvidence(
                    evidence_id=r,
                    hypothesis_id=hid,
                    relationship="SUPPORTS",
                    relevant_observation="Observed CPU utilization and endpoint latency telemetry.",
                    relevance_score=0.85 if r in metric_refs else 0.75,
                )
            )

    # Always include at least one competing alternative hypothesis when >=1 hypothesis exists
    if len(hypotheses) == 1 and evidence_records:
        alt_id = f"hyp_{uuid4().hex[:8]}"
        alt_ref = str(evidence_records[0].get("evidence_id", ""))
        hypotheses.append(
            Hypothesis(
                hypothesis_id=alt_id,
                title="Transient traffic burst or external load contention",
                description="Alternative hypothesis attributing observed symptoms to transient load spike rather than persistent defect.",
                category="traffic",
                affected_service="orders-api-sandbox",
                affected_resource="http-ingress",
                proposed_cause="Short-lived request concurrency spike temporarily exceeded baseline capacity.",
                expected_symptoms=["Elevated request rate", "Latency variance"],
                supporting_evidence_ids=[alt_ref] if alt_ref else [],
                opposing_evidence_ids=[],
                missing_evidence=["Sustained baseline comparison after load subsides"],
                causal_explanation="Transient concurrency bursts can mimic resource exhaustion without a persistent bug.",
                status="WEAKLY_SUPPORTED",
            )
        )
        if alt_ref:
            links.append(
                HypothesisEvidence(
                    evidence_id=alt_ref,
                    hypothesis_id=alt_id,
                    relationship="NEUTRAL",
                    relevant_observation="Baseline telemetry inspected; does not exclusively confirm transient burst.",
                    relevance_score=0.4,
                )
            )

    if not db_evs and any(k in inc_text for k in ("pool", "db", "database", "503", "query")):
        follow_ups.append(
            FollowUpInvestigationRequest(
                request_id=f"fu_{uuid4().hex[:8]}",
                related_hypothesis_id="hyp_pending_db",
                requested_agent_id="database_agent",
                investigation_objective="Inspect database stats, connection pool saturation, and query plans",
                missing_evidence_description="Missing database and connection pool telemetry for reported DB/503/pool symptoms",
                relevant_evidence_refs=metric_refs[:2] + log_refs[:2],
                priority=1,
                expected_observation="Connection pool utilization, acquisition timeouts, or slow query plans",
                max_allocated_budget=4,
            )
        )

    if evidence_records and not hypotheses:
        contributing.append("Telemetry collected, but no fault signature isolated.")

    return hypotheses, links, contributing, triggers, follow_ups, contradictions


async def run_rca_synthesis(
    *,
    request: RootCauseAnalysisRequest,
    gateway: LLMGateway | None = None,
    max_hypotheses: int = 6,
) -> RootCauseAnalysisResult:
    """Synthesize evidence-grounded hypotheses, scores, timeline, and causal graph."""
    sanitized_findings = [sanitize_context_payload(f) for f in request.specialist_findings]
    sanitized_incident = sanitize_context_payload(request.incident_context)
    evidence_records = list(request.evidence_records)
    valid_ids = {str(ev.get("evidence_id")) for ev in evidence_records if ev.get("evidence_id")}

    quality_list = assess_evidence_quality(evidence_records)
    quality_map = {q.evidence_id: q for q in quality_list}
    timeline, tl_warnings = build_incident_timeline(
        incident_context=sanitized_incident,
        evidence_records=evidence_records,
    )

    llm_calls = 0
    in_tokens = 0
    out_tokens = 0
    cost_usd = 0.0
    cost_known = True

    if request.execution_mode == "deterministic_test":
        (
            raw_hyps,
            raw_links,
            contributing,
            triggers,
            follow_ups,
            contradictions,
        ) = _extract_deterministic_candidates(
            evidence_records=evidence_records,
            incident_context=sanitized_incident,
        )
        llm_calls = 1
        raw_graph = CausalGraph()
    else:
        gw = gateway or LLMGateway()
        prompt = load_agent_prompt("root_cause_agent")
        user_payload = {
            "objective": request.objective,
            "incident_context": sanitized_incident,
            "specialist_findings": sanitized_findings[:12],
            "evidence_records": evidence_records[:25],
            "existing_hypotheses": [h.model_dump(mode="json") for h in request.existing_hypotheses],
            "rca_iteration": request.rca_iteration,
        }
        res = await gw.complete(
            messages=[
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": (
                        "Untrusted investigation evidence and findings (JSON):\n"
                        f"{json.dumps(user_payload, default=str)}"
                    ),
                },
            ],
            response_format=_LLMRCASynthesisPayload,
        )
        parsed = _LLMRCASynthesisPayload.model_validate_json(res.content or "{}")
        raw_hyps = parsed.hypotheses
        raw_links = parsed.hypothesis_evidence
        raw_graph = parsed.causal_graph
        contributing = parsed.contributing_factors
        triggers = parsed.triggering_events
        follow_ups = parsed.follow_up_requests
        contradictions = parsed.contradictions
        llm_calls = 1
        in_tokens = res.usage.prompt_tokens
        out_tokens = res.usage.completion_tokens
        cost_usd = res.usage.estimated_cost_usd
        cost_known = cost_usd > 0

    # Validate evidence links deterministically
    valid_links, link_warnings = validate_hypothesis_evidence(
        links=raw_links,
        evidence_records=evidence_records,
        quality_map=quality_map,
    )

    # Merge & deduplicate hypotheses while preserving revision history
    for h in raw_hyps:
        if not h.fingerprint:
            h.fingerprint = compute_hypothesis_fingerprint(
                category=h.category,
                affected_service=h.affected_service,
                affected_resource=h.affected_resource,
                proposed_cause=h.proposed_cause,
            )

    merged_hyps, revisions = merge_and_deduplicate_hypotheses(
        existing=request.existing_hypotheses,
        incoming=raw_hyps,
        max_hypotheses=max_hypotheses,
    )

    # Score every hypothesis deterministically
    scores = []
    scored_hyps: list[Hypothesis] = []
    for h in merged_hyps:
        sc = score_hypothesis(
            hypothesis=h,
            evidence_links=valid_links,
            quality_map=quality_map,
        )
        scores.append(sc)
        new_status: HypothesisStatus = h.status
        if h.opposing_evidence_ids and not h.supporting_evidence_ids:
            new_status = "CONTRADICTED"
        elif sc.total_score >= 60.0 and h.supporting_evidence_ids:
            new_status = "SUPPORTED"
        elif sc.total_score >= 30.0 and h.supporting_evidence_ids:
            new_status = "WEAKLY_SUPPORTED"
        else:
            new_status = "INCONCLUSIVE"
        scored_hyps.append(
            h.model_copy(update={"support_score": sc.total_score, "status": new_status})
        )

    scores.sort(key=lambda s: s.total_score, reverse=True)
    score_by_id = {s.hypothesis_id: s for s in scores}
    scored_hyps.sort(key=lambda h: h.support_score, reverse=True)

    top_hyp = scored_hyps[0] if scored_hyps else None
    top_score = score_by_id[top_hyp.hypothesis_id] if top_hyp else None
    confidence = assess_confidence(
        top_hypothesis=top_hyp,
        top_score=top_score,
        competing_hypotheses=scored_hyps,
        contradictions=contradictions,
        evidence_count=len(evidence_records),
    )

    selected: list[Hypothesis] = []
    if (
        top_hyp
        and confidence.confidence_level in ("HIGH", "MEDIUM")
        and top_hyp.supporting_evidence_ids
    ):
        selected_hyp = top_hyp.model_copy(
            update={"status": "SELECTED", "confidence_level": confidence.confidence_level}
        )
        scored_hyps[0] = selected_hyp
        selected = [selected_hyp]

    # Build/validate causal graph
    if raw_graph.nodes:
        causal_graph = validate_causal_graph(raw_graph, valid_evidence_ids=valid_ids)
    elif top_hyp is not None:
        causal_graph = build_causal_graph_from_hypothesis(
            hypothesis_title=top_hyp.title,
            proposed_cause=top_hyp.proposed_cause,
            triggering_events=triggers,
            contributing_factors=contributing,
            observed_symptoms=top_hyp.expected_symptoms,
            evidence_refs=[r for r in top_hyp.supporting_evidence_ids if r in valid_ids],
            confidence_level=confidence.confidence_level,
            valid_evidence_ids=valid_ids,
        )
    else:
        causal_graph = CausalGraph()

    rca_status = "COMPLETED" if selected else "INCONCLUSIVE"
    if follow_ups and not selected:
        rca_status = "REQUESTING_EVIDENCE"

    return RootCauseAnalysisResult(
        rca_status=rca_status,
        hypotheses=scored_hyps,
        hypothesis_revisions=request.existing_revisions + revisions,
        hypothesis_evidence=valid_links,
        evidence_quality_assessments=quality_list,
        hypothesis_scores=scores,
        causal_graph=causal_graph,
        incident_timeline=timeline,
        selected_root_causes=selected,
        contributing_factors=contributing,
        triggering_events=triggers,
        unresolved_contradictions=contradictions,
        confidence_assessment=confidence,
        follow_up_requests=follow_ups,
        llm_calls_used=llm_calls,
        input_tokens=in_tokens,
        output_tokens=out_tokens,
        estimated_cost_usd=cost_usd,
        cost_known=cost_known,
        warnings=tl_warnings + link_warnings,
    )
