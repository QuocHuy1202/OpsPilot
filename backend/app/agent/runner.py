"""Investigation runner executing the LangGraph Multi-Agent workflow with persistence."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langgraph.types import Command
from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.budget import BudgetManager
from app.agent.checkpoint import open_checkpointer
from app.agent.events import InvestigationEventEmitter
from app.agent.graph import (
    GraphRuntimeContext,
    build_investigation_graph,
    register_runtime_context,
    unregister_runtime_context,
)
from app.agent.llm import LLMGateway
from app.db.models import (
    AgentRun,
    Incident,
    Investigation,
    InvestigationTaskRecord,
    RCAHypothesisEvidenceRecord,
    RCAHypothesisRecord,
    RCAReportRecord,
    RCAReviewRecord,
)
from app.observability.metrics import (
    INVESTIGATION_RUNS_TOTAL,
    RCA_CONTRADICTIONS_TOTAL,
    RCA_CRITIC_REVIEWS_TOTAL,
    RCA_FOLLOW_UPS_TOTAL,
    RCA_HYPOTHESES_TOTAL,
    RCA_RUNS_TOTAL,
)
from app.services.observability_service import record_audit_log

_TRACER = trace.get_tracer("opspilot.agent.runner")


async def run_investigation_by_id(
    investigation_id: UUID,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    gateway: LLMGateway | None = None,
    checkpointer_override: Any = None,
    resume: bool = False,
) -> Investigation:
    """Execute or resume a durable Multi-Agent investigation."""
    async with session_factory() as session:
        inv = (
            await session.execute(select(Investigation).where(Investigation.id == investigation_id))
        ).scalar_one_or_none()
        if inv is None:
            raise ValueError(f"Investigation {investigation_id} not found")

        if inv.status in ("CANCELLED", "CANCELLING"):
            inv.status = "CANCELLED"
            inv.ended_at = datetime.now(UTC)
            await session.commit()
            return inv

        incident = (
            await session.execute(select(Incident).where(Incident.id == inv.incident_id))
        ).scalar_one()

        agent_run = AgentRun(
            workspace_id=inv.workspace_id,
            incident_id=inv.incident_id,
            initiated_by=inv.initiated_by,
            status="running",
            model=inv.execution_mode,
            trace_id="",
        )
        session.add(agent_run)
        await session.flush()

        inv.agent_run_id = agent_run.id
        inv.status = "RUNNING"
        inv.started_at = inv.started_at or datetime.now(UTC)
        await session.commit()

        ws_id = inv.workspace_id
        proj_id = inv.project_id
        svc_id = inv.service_id
        inc_id = inv.incident_id
        user_id = inv.initiated_by
        thread_id = inv.thread_id
        objective = inv.objective
        exec_mode = inv.execution_mode
        inc_ctx = {
            "incident_id": str(incident.id),
            "title": incident.title,
            "description": incident.description,
            "severity": incident.severity,
            "opened_at": incident.opened_at.isoformat(),
        }

    emitter = InvestigationEventEmitter(
        investigation_id=investigation_id,
        workspace_id=ws_id,
        session_factory=session_factory,
    )
    await emitter.initialize_sequence()
    budget = BudgetManager.from_settings()

    async def _is_cancelling() -> bool:
        async with session_factory() as s:
            st = (
                await s.execute(
                    select(Investigation.status).where(Investigation.id == investigation_id)
                )
            ).scalar_one_or_none()
            return st in ("CANCELLING", "CANCELLED")

    rt = GraphRuntimeContext(
        budget=budget,
        session_factory=session_factory,
        emit_event=emitter.emit,
        is_cancelling=_is_cancelling,
        gateway=gateway,
    )
    register_runtime_context(str(investigation_id), rt)

    final_state: dict[str, Any] = {}
    error_msg: str | None = None
    try:
        with _TRACER.start_as_current_span("investigation.execute") as span:
            span.set_attribute("investigation.id", str(investigation_id))
            config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 50}

            async def _invoke_graph(cp: Any) -> dict[str, Any]:
                graph = build_investigation_graph(checkpointer=cp)
                if resume:
                    existing = await graph.aget_state(config)
                    if existing and existing.values:
                        intrs = getattr(existing, "interrupts", None) or []
                        if intrs:
                            resume_map: dict[Any, Any] = {
                                intr.id: {"resumed": True}
                                for intr in intrs
                                if getattr(intr, "id", None)
                            }
                            resume_payload: Any = resume_map if resume_map else {"resumed": True}
                            return dict(
                                await graph.ainvoke(
                                    Command(resume=resume_payload),
                                    config=config,
                                )
                            )
                        if existing.tasks:
                            return dict(
                                await graph.ainvoke(
                                    Command(resume={"resumed": True}), config=config
                                )
                            )
                        return dict(await graph.ainvoke(None, config=config))

                initial_state = {
                    "investigation_id": str(investigation_id),
                    "incident_id": str(inc_id),
                    "workspace_id": str(ws_id),
                    "project_id": str(proj_id),
                    "service_id": str(svc_id) if svc_id else "",
                    "agent_run_id": str(agent_run.id),
                    "caller_user_id": str(user_id),
                    "caller_role": "investigator",
                    "request_id": f"inv-{str(investigation_id)[:8]}",
                    "trace_id": "",
                    "investigation_objective": objective,
                    "incident_context": inc_ctx,
                    "observation_time_range": {"lookback_minutes": 15},
                    "investigation_status": "RUNNING",
                    "execution_mode": exec_mode,
                    "cancellation_requested": False,
                }
                return dict(await graph.ainvoke(initial_state, config=config))

            if checkpointer_override is not None:
                final_state = await _invoke_graph(checkpointer_override)
            else:
                async with open_checkpointer() as cp:
                    final_state = await _invoke_graph(cp)
    except Exception as exc:
        error_msg = f"{type(exc).__name__}: {str(exc)[:300]}"
    finally:
        unregister_runtime_context(str(investigation_id))

    async with session_factory() as session:
        inv = (
            await session.execute(select(Investigation).where(Investigation.id == investigation_id))
        ).scalar_one()
        run_row = (
            await session.execute(select(AgentRun).where(AgentRun.id == agent_run.id))
        ).scalar_one()

        if error_msg:
            inv.status = "FAILED"
            inv.error_message = error_msg
            run_row.status = "failed"
            run_row.error_message = error_msg
        elif final_state.get("__interrupt__"):
            inv.status = (
                "WAITING_FOR_USER"
                if exec_mode == "antigravity_interactive"
                else "WAITING_FOR_RUNTIME"
            )
            inv.plan_version = int(final_state.get("plan_version") or 0)
            inv.investigation_plan = list(final_state.get("investigation_plan") or [])
            run_row.status = inv.status.lower()
        else:
            inv.status = str(final_state.get("investigation_status", "COMPLETED"))
            inv.plan_version = int(final_state.get("plan_version") or 0)
            inv.investigation_plan = list(final_state.get("investigation_plan") or [])
            inv.summary = str(final_state.get("investigation_summary") or "")
            inv.candidate_explanations = list(final_state.get("candidate_explanations") or [])
            inv.contradictions = list(final_state.get("contradictions") or [])
            inv.unresolved_questions = list(final_state.get("unresolved_questions") or [])
            inv.critic_findings = dict(final_state.get("critic_findings") or {})
            inv.evidence_records = list(final_state.get("evidence_records") or [])
            inv.budget_snapshot = budget.snapshot()
            run_row.status = inv.status.lower()
            run_row.tokens_used = budget.input_tokens + budget.output_tokens
            run_row.cost_usd = budget.estimated_cost_usd

            for finding in final_state.get("agent_findings") or []:
                tid = str(finding.get("task_id", ""))
                existing_rec = (
                    await session.execute(
                        select(InvestigationTaskRecord).where(
                            InvestigationTaskRecord.investigation_id == inv.id,
                            InvestigationTaskRecord.task_id == tid,
                        )
                    )
                ).scalar_one_or_none()
                if existing_rec is None:
                    session.add(
                        InvestigationTaskRecord(
                            investigation_id=inv.id,
                            workspace_id=inv.workspace_id,
                            task_id=tid,
                            fingerprint="",
                            assigned_agent_id=str(finding.get("agent_id", "")),
                            objective="",
                            status=str(finding.get("status", "COMPLETED")),
                            tool_calls_used=int(finding.get("tool_calls_used", 0)),
                            llm_calls_used=int(finding.get("llm_calls_used", 0)),
                            tokens_used=int(finding.get("tokens_used", 0)),
                            estimated_cost_usd=float(finding.get("estimated_cost_usd", 0.0)),
                            findings_json=finding,
                            evidence_refs=list(finding.get("evidence_refs") or []),
                        )
                    )

            rca_report = final_state.get("rca_report") or {}
            if rca_report and rca_report.get("report_id"):
                rca_status = str(final_state.get("rca_status", "INCONCLUSIVE"))
                conf_level = str(
                    (final_state.get("confidence_assessment") or {}).get(
                        "confidence_level", "INSUFFICIENT_EVIDENCE"
                    )
                )
                critic_verdict = str(
                    (final_state.get("rca_review_result") or {}).get(
                        "verdict", "INSUFFICIENT_EVIDENCE"
                    )
                )
                session.add(
                    RCAReportRecord(
                        investigation_id=inv.id,
                        workspace_id=inv.workspace_id,
                        incident_id=inv.incident_id,
                        report_id=str(rca_report["report_id"]),
                        report_version=int(rca_report.get("report_version", 1)),
                        rca_status=rca_status,
                        confidence_level=conf_level,
                        critic_verdict=critic_verdict,
                        executive_summary=str(rca_report.get("executive_summary", "")),
                        report_json=rca_report,
                    )
                )
                for h in final_state.get("hypotheses") or []:
                    session.add(
                        RCAHypothesisRecord(
                            investigation_id=inv.id,
                            workspace_id=inv.workspace_id,
                            hypothesis_id=str(h.get("hypothesis_id", "")),
                            revision=int(h.get("revision", 1)),
                            title=str(h.get("title", ""))[:300],
                            category=str(h.get("category", "unknown"))[:64],
                            affected_service=str(h.get("affected_service", "unknown"))[:128],
                            status=str(h.get("status", "INCONCLUSIVE")),
                            confidence_level=str(
                                h.get("confidence_level", "INSUFFICIENT_EVIDENCE")
                            ),
                            support_score=float(h.get("support_score", 0.0)),
                            hypothesis_json=h,
                        )
                    )
                for lk in final_state.get("hypothesis_evidence") or []:
                    session.add(
                        RCAHypothesisEvidenceRecord(
                            investigation_id=inv.id,
                            workspace_id=inv.workspace_id,
                            hypothesis_id=str(lk.get("hypothesis_id", "")),
                            evidence_id=str(lk.get("evidence_id", "")),
                            relationship=str(lk.get("relationship", "NEUTRAL")),
                            relevance_score=float(lk.get("relevance_score", 0.5)),
                            quality_score=float(lk.get("quality_score", 0.5)),
                            explanation=str(lk.get("explanation", "")),
                        )
                    )
                rca_rev = final_state.get("rca_review_result") or {}
                if rca_rev:
                    session.add(
                        RCAReviewRecord(
                            investigation_id=inv.id,
                            workspace_id=inv.workspace_id,
                            verdict=critic_verdict,
                            review_json=rca_rev,
                        )
                    )
                RCA_RUNS_TOTAL.labels(status=rca_status).inc()
                RCA_CRITIC_REVIEWS_TOTAL.labels(verdict=critic_verdict).inc()
                hyps_count = len(final_state.get("hypotheses") or [])
                if hyps_count:
                    RCA_HYPOTHESES_TOTAL.inc(hyps_count)
                fu_count = len(final_state.get("rca_follow_up_requests") or [])
                if fu_count:
                    RCA_FOLLOW_UPS_TOTAL.inc(fu_count)
                cont_count = len(final_state.get("unresolved_contradictions") or [])
                if cont_count:
                    RCA_CONTRADICTIONS_TOTAL.inc(cont_count)

        now = datetime.now(UTC)
        inv.ended_at = now
        run_row.ended_at = now
        INVESTIGATION_RUNS_TOTAL.labels(status=inv.status).inc()

        await record_audit_log(
            session,
            workspace_id=inv.workspace_id,
            actor_id=inv.initiated_by,
            action=f"investigation.{inv.status.lower()}",
            target_type="investigation",
            target_id=str(inv.id),
            metadata={"evidence_count": len(inv.evidence_records)},
        )
        await session.commit()
        return inv
