"""Task delegation, deterministic fingerprinting, and deduplication."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.agent.contracts import InvestigationTask, TaskAllocation
from app.agent.registry import AgentRegistry


def compute_task_fingerprint(*, agent_id: str, objective: str) -> str:
    """Compute deterministic fingerprint to prevent duplicate task delegation."""
    normalized = json.dumps(
        {"agent_id": agent_id, "objective": " ".join(objective.lower().split())},
        sort_keys=True,
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def create_delegated_tasks(
    *,
    allocations: list[TaskAllocation],
    existing_fingerprints: list[str],
    registry: AgentRegistry,
    deadline_utc: datetime,
    max_tasks: int,
    already_delegated: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate allocations, deduplicate by fingerprint, and build InvestigationTask dicts."""
    seen = set(existing_fingerprints)
    created: list[dict[str, Any]] = []
    warnings: list[str] = []
    now = datetime.now(UTC)

    for alloc in allocations:
        if already_delegated + len(created) >= max_tasks:
            warnings.append("Global AGENT_MAX_TASKS cap reached; remaining allocations skipped")
            break
        try:
            agent_def = registry.resolve(alloc.assigned_agent_id)
        except KeyError:
            warnings.append(f"Rejected unknown agent ID: {alloc.assigned_agent_id}")
            continue
        if agent_def.model_role != "specialist" or not agent_def.enabled:
            warnings.append(f"Rejected non-specialist or disabled agent: {alloc.assigned_agent_id}")
            continue

        fp = compute_task_fingerprint(agent_id=alloc.assigned_agent_id, objective=alloc.objective)
        if fp in seen:
            warnings.append(f"Skipped duplicate task for {alloc.assigned_agent_id}")
            continue
        seen.add(fp)

        task_deadline = min(deadline_utc, now + timedelta(seconds=agent_def.max_duration_seconds))
        task = InvestigationTask(
            task_id=f"task_{uuid4().hex[:12]}",
            fingerprint=fp,
            assigned_agent_id=alloc.assigned_agent_id,
            objective=alloc.objective,
            priority=alloc.priority,
            status="PENDING",
            created_at=now,
            execution_deadline=task_deadline,
            allocated_budget=min(alloc.max_tool_calls, agent_def.max_tool_calls),
        )
        created.append(task.model_dump(mode="json"))

    return created, warnings
