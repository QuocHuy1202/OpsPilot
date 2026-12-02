"""Per-agent contribution metrics tracking."""

from typing import Any

from app.agent.optimization.contracts import AgentContributionRecord


def compute_agent_contributions(
    task_records: list[dict[str, Any]],
) -> list[AgentContributionRecord]:
    """Aggregate unique vs duplicate evidence and accepted/rejected findings per Agent role."""
    seen_global: set[str] = set()
    by_agent: dict[str, AgentContributionRecord] = {}

    for t in task_records:
        aid = str(t.get("assigned_agent_id", "unknown"))
        rec = by_agent.setdefault(aid, AgentContributionRecord(agent_id=aid))
        status = str(t.get("status", ""))
        if status == "COMPLETED":
            rec.tasks_completed += 1
            rec.findings_accepted += 1
        elif status in ("FAILED", "REJECTED"):
            rec.findings_rejected += 1
        rec.tool_calls_used += int(t.get("tool_calls_used", 0) or 0)

        for ref in t.get("evidence_refs") or []:
            sref = str(ref)
            if sref in seen_global:
                rec.duplicate_evidence_refs += 1
            else:
                seen_global.add(sref)
                rec.unique_evidence_refs += 1

    return sorted(by_agent.values(), key=lambda x: x.agent_id)
