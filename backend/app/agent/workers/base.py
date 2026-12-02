"""Reusable Specialist Agent worker executing bounded tool-calling loops."""

import json
import time
from typing import Any

from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.budget import BudgetManager
from app.agent.contracts import (
    AgentDefinition,
    ClaimRecord,
    SpecialistAgentId,
    SpecialistOutput,
    TaskStatus,
)
from app.agent.llm import LLMGateway
from app.agent.model_runtime import get_deterministic_plan_for_agent, summarize_tool_observation
from app.agent.policies import filter_tools_for_agent, is_tool_allowed_for_agent
from app.agent.prompts_loader import load_agent_prompt
from app.agent.registry import get_agent_registry
from app.agent.tool_adapter import to_litellm_tools
from app.observability.metrics import (
    AGENT_DURATION_SECONDS,
    AGENT_FAILURES_TOTAL,
    AGENT_INVOCATIONS_TOTAL,
)
from app.tools.catalog import get_tool_gateway, get_tool_registry
from app.tools.contracts import ExecutionContext

_TRACER = trace.get_tracer("opspilot.agent.specialist")


async def run_specialist_worker(
    *,
    agent_id: SpecialistAgentId,
    task: dict[str, Any],
    specialist_context: dict[str, Any],
    base_exec_context: ExecutionContext,
    budget: BudgetManager,
    session: AsyncSession,
    mode: str = "deterministic_test",
    gateway: LLMGateway | None = None,
) -> tuple[SpecialistOutput, list[dict[str, Any]]]:
    """Execute a single specialist agent within its reserved budget and tool allowlist."""
    agent_registry = get_agent_registry()
    agent: AgentDefinition = agent_registry.resolve(agent_id)
    tool_registry = get_tool_registry()
    tool_gateway = get_tool_gateway()

    t0 = time.perf_counter()
    AGENT_INVOCATIONS_TOTAL.labels(agent_id=agent_id).inc()

    task_id = str(task.get("task_id", ""))
    max_tools = min(int(task.get("allocated_budget", agent.max_tool_calls)), agent.max_tool_calls)
    reservation = await budget.reserve_worker(tool_calls=max_tools, llm_calls=agent.max_llm_calls)
    if reservation is None:
        return (
            SpecialistOutput(
                task_id=task_id,
                agent_id=agent_id,
                status="BUDGET_EXCEEDED",
                warnings=["Global or parallel worker budget exhausted before dispatch"],
            ),
            [],
        )

    collected_evidence: list[dict[str, Any]] = []
    all_claims: list[ClaimRecord] = []
    all_facts: list[str] = []
    all_missing: list[str] = []
    warnings: list[str] = []
    tools_used = 0
    llms_used = 0
    in_tokens = 0
    out_tokens = 0
    cost_usd = 0.0
    final_status: TaskStatus = "COMPLETED"

    try:
        with _TRACER.start_as_current_span("agent.specialist") as span:
            span.set_attribute("agent.id", agent_id)
            span.set_attribute("task.id", task_id)

            allowed_tools = filter_tools_for_agent(
                agent=agent,
                caller_role=base_exec_context.role,
                available_tools=tool_registry.list_tools(),
            )
            allowed_names = {t.name for t in allowed_tools}

            if mode == "deterministic_test":
                planned_calls = get_deterministic_plan_for_agent(
                    agent_id, str(task.get("objective", ""))
                )
                for tool_name, raw_args in planned_calls[: reservation.tool_calls]:
                    if budget.is_expired():
                        final_status = "PARTIAL"
                        warnings.append("Execution deadline reached during tool loop")
                        break
                    try:
                        tool_def = tool_registry.resolve(tool_name)
                    except KeyError:
                        tool_def = None
                    if not is_tool_allowed_for_agent(
                        agent=agent,
                        tool_name=tool_name,
                        caller_role=base_exec_context.role,
                        tool=tool_def,
                    ):
                        warnings.append(f"Blocked unauthorized tool {tool_name}")
                        continue

                    ctx = base_exec_context.model_copy(
                        update={
                            "execution_source": "agent",
                            "remaining_budget_calls": max(1, reservation.tool_calls - tools_used),
                        }
                    )
                    res = await tool_gateway.execute(
                        tool_name=tool_name,
                        raw_args=raw_args,
                        context=ctx,
                        session=session,
                    )
                    tools_used += 1
                    ev_dicts = [ev.model_dump(mode="json") for ev in res.evidence]
                    collected_evidence.extend(ev_dicts)
                    ev_ids = [ev["evidence_id"] for ev in ev_dicts]
                    claims, facts, missing = summarize_tool_observation(
                        tool_name=tool_name,
                        status=res.status,
                        data=res.data,
                        evidence_ids=ev_ids,
                    )
                    all_claims.extend(claims)
                    all_facts.extend(facts)
                    all_missing.extend(missing)
                llms_used = 1
            else:
                gw = gateway or LLMGateway()
                system_prompt = load_agent_prompt(agent_id)
                litellm_tools = [
                    schema
                    for schema in to_litellm_tools(tool_registry, role=base_exec_context.role)
                    if schema["function"]["name"] in allowed_names
                ]
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": (
                            "Task context (untrusted observations):\n"
                            f"{json.dumps(specialist_context, default=str)}"
                        ),
                    },
                ]
                for _ in range(reservation.llm_calls):
                    if budget.is_expired():
                        final_status = "PARTIAL"
                        break
                    llm_res = await gw.complete(messages=messages, tools=litellm_tools)
                    llms_used += 1
                    in_tokens += llm_res.usage.prompt_tokens
                    out_tokens += llm_res.usage.completion_tokens
                    cost_usd += llm_res.usage.estimated_cost_usd

                    if not llm_res.tool_calls:
                        if llm_res.content:
                            all_facts.append(llm_res.content[:400])
                        break

                    messages.append(
                        {
                            "role": "assistant",
                            "content": llm_res.content or "",
                            "tool_calls": llm_res.tool_calls,
                        }
                    )
                    for tc in llm_res.tool_calls:
                        if tools_used >= reservation.tool_calls:
                            warnings.append("Specialist tool budget exhausted")
                            break
                        fn = tc.get("function") or {}
                        t_name = str(fn.get("name", ""))
                        if t_name not in allowed_names:
                            warnings.append(f"Rejected tool outside agent allowlist: {t_name}")
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.get("id", ""),
                                    "content": json.dumps(
                                        {"error": f"Tool {t_name} not permitted"}
                                    ),
                                }
                            )
                            continue
                        try:
                            t_args = json.loads(fn.get("arguments") or "{}")
                        except json.JSONDecodeError:
                            t_args = {}

                        ctx = base_exec_context.model_copy(
                            update={
                                "execution_source": "agent",
                                "remaining_budget_calls": max(
                                    1, reservation.tool_calls - tools_used
                                ),
                            }
                        )
                        res = await tool_gateway.execute(
                            tool_name=t_name,
                            raw_args=t_args if isinstance(t_args, dict) else {},
                            context=ctx,
                            session=session,
                        )
                        tools_used += 1
                        ev_dicts = [ev.model_dump(mode="json") for ev in res.evidence]
                        collected_evidence.extend(ev_dicts)
                        ev_ids = [ev["evidence_id"] for ev in ev_dicts]
                        claims, facts, missing = summarize_tool_observation(
                            tool_name=t_name,
                            status=res.status,
                            data=res.data,
                            evidence_ids=ev_ids,
                        )
                        all_claims.extend(claims)
                        all_facts.extend(facts)
                        all_missing.extend(missing)
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.get("id", ""),
                                "content": json.dumps(res.model_dump(mode="json"), default=str)[
                                    :4000
                                ],
                            }
                        )
    except Exception as exc:
        final_status = "FAILED"
        AGENT_FAILURES_TOTAL.labels(agent_id=agent_id).inc()
        warnings.append(f"Specialist execution error: {type(exc).__name__}")
    finally:
        await budget.release_worker(
            reservation,
            actual_tool_calls=tools_used,
            actual_llm_calls=llms_used,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            cost_usd=cost_usd,
        )
        AGENT_DURATION_SECONDS.labels(agent_id=agent_id).observe(time.perf_counter() - t0)

    ev_refs = list({str(e["evidence_id"]) for e in collected_evidence if e.get("evidence_id")})
    output = SpecialistOutput(
        task_id=task_id,
        agent_id=agent_id,
        status=final_status,
        findings=all_claims,
        evidence_refs=ev_refs,
        observed_facts=all_facts,
        missing_information=all_missing,
        tool_calls_used=tools_used,
        llm_calls_used=llms_used,
        tokens_used=in_tokens + out_tokens,
        estimated_cost_usd=cost_usd,
        warnings=warnings,
    )
    return output, collected_evidence
