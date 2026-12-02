"""Unit tests for Phase 4 Multi-Agent contracts, registry, budget, evidence, and prompts."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.agent.budget import BudgetManager
from app.agent.contracts import AgentId, TaskAllocation
from app.agent.evidence import validate_evidence_references
from app.agent.policies import filter_tools_for_agent, is_tool_allowed_for_agent
from app.agent.prompts_loader import load_agent_prompt
from app.agent.registry import DuplicateAgentError, get_agent_registry
from app.agent.state import merge_token_usage, merge_unique_dicts, merge_unique_strings
from app.agent.task_manager import create_delegated_tasks
from app.tools.catalog import get_tool_registry


def test_agent_registry_and_prompts() -> None:
    """All 10 agents are registered with valid prompts and strict tool allowlists."""
    reg = get_agent_registry()
    agents = reg.list_agents()
    assert len(agents) == 10
    expected_ids: set[AgentId] = {
        "supervisor",
        "metrics_agent",
        "log_agent",
        "database_agent",
        "code_agent",
        "service_agent",
        "critic_agent",
        "root_cause_agent",
        "remediation_agent",
        "verification_agent",
    }
    assert {a.agent_id for a in agents} == expected_ids

    for a in agents:
        prompt = load_agent_prompt(a.agent_id)
        assert len(prompt) > 30
        assert "INC-001" not in prompt

    with pytest.raises(DuplicateAgentError):
        reg.register(agents[0])


def test_agent_tool_allowlist_enforcement() -> None:
    """Specialists only see and can invoke tools in their explicit allowlist."""
    agent_reg = get_agent_registry()
    tool_reg = get_tool_registry()
    db_agent = agent_reg.resolve("database_agent")

    allowed = filter_tools_for_agent(
        agent=db_agent,
        caller_role="investigator",
        available_tools=tool_reg.list_tools(),
    )
    assert {t.name for t in allowed} == {
        "get_database_stats",
        "get_slow_queries",
        "get_connection_pool_stats",
        "get_table_indexes",
        "explain_query",
    }
    assert not is_tool_allowed_for_agent(
        agent=db_agent,
        tool_name="get_git_diff",
        caller_role="investigator",
        tool=tool_reg.resolve("get_git_diff"),
    )


def test_task_deduplication_and_state_reducers() -> None:
    """Task manager deduplicates fingerprints and state reducers merge safely."""
    reg = get_agent_registry()
    allocs = [
        TaskAllocation(assigned_agent_id="metrics_agent", objective="Check p95 latency"),
        TaskAllocation(assigned_agent_id="metrics_agent", objective="check  p95   latency"),
    ]
    tasks, warnings = create_delegated_tasks(
        allocations=allocs,
        existing_fingerprints=[],
        registry=reg,
        deadline_utc=datetime.now(UTC) + timedelta(minutes=2),
        max_tasks=10,
        already_delegated=0,
    )
    assert len(tasks) == 1
    assert any("duplicate" in w.lower() for w in warnings)

    merged_ev = merge_unique_dicts(
        [{"evidence_id": "ev_1", "v": 1}],
        [{"evidence_id": "ev_1", "v": 2}, {"evidence_id": "ev_2", "v": 3}],
    )
    assert [e["evidence_id"] for e in merged_ev] == ["ev_1", "ev_2"]
    assert merge_unique_strings(["a"], ["a", "b"]) == ["a", "b"]
    assert merge_token_usage(
        {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7}, {"total_tokens": 3}
    ) == {
        "input_tokens": 5,
        "output_tokens": 2,
        "total_tokens": 10,
    }


def test_evidence_reference_validation() -> None:
    """Claims without valid evidence_refs are flagged as unsupported."""
    supported, unsupported = validate_evidence_references(
        findings=[
            {
                "findings": [
                    {"statement": "p95 is 9.6ms", "evidence_refs": ["ev_1"]},
                    {"statement": "invented claim", "evidence_refs": ["ev_missing"]},
                ]
            }
        ],
        evidence_records=[{"evidence_id": "ev_1"}],
    )
    assert supported == ["p95 is 9.6ms"]
    assert unsupported == ["invented claim"]


async def test_concurrent_budget_reservations() -> None:
    """Concurrent workers cannot overspend max_parallel_workers or max_tasks."""
    budget = BudgetManager(
        max_supervisor_rounds=4,
        max_tasks=3,
        max_parallel_workers=2,
        max_tool_calls=10,
        max_llm_calls=10,
        max_total_tokens=1000,
        max_duration_seconds=60,
        max_estimated_cost_usd=0.25,
    )
    r1, r2, r3 = await asyncio.gather(
        budget.reserve_worker(tool_calls=3, llm_calls=2),
        budget.reserve_worker(tool_calls=3, llm_calls=2),
        budget.reserve_worker(tool_calls=3, llm_calls=2),
    )
    granted = [r for r in (r1, r2, r3) if r is not None]
    assert len(granted) == 2
    for r in granted:
        await budget.release_worker(r, actual_tool_calls=1, actual_llm_calls=1)
    assert budget.active_workers == 0
    assert budget.tool_calls_used == 2
