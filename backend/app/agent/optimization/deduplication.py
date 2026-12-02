"""Deterministic task fingerprinting and deduplication."""

import hashlib
import json
from typing import Any


def compute_task_fingerprint(
    *,
    workspace_id: str,
    investigation_id: str,
    agent_role: str,
    objective: str,
    target_service: str = "orders-api-sandbox",
    time_range: str = "15m",
    required_tools: list[str] | None = None,
    task_version: int = 1,
) -> str:
    """Compute canonical SHA-256 task fingerprint preserving distinct scopes and versions."""
    payload = {
        "workspace_id": workspace_id,
        "investigation_id": investigation_id,
        "agent_role": agent_role,
        "objective": " ".join(objective.lower().split()),
        "target_service": target_service,
        "time_range": time_range,
        "required_tools": sorted(required_tools or []),
        "task_version": task_version,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def deduplicate_task_requests(
    tasks: list[dict[str, Any]],
    *,
    workspace_id: str,
    investigation_id: str,
) -> tuple[list[dict[str, Any]], int]:
    """Filter exact duplicate tasks while preserving distinct roles, targets, or time ranges."""
    seen: set[str] = set()
    kept: list[dict[str, Any]] = []
    deduped = 0
    for t in tasks:
        fp = compute_task_fingerprint(
            workspace_id=workspace_id,
            investigation_id=investigation_id,
            agent_role=str(t.get("assigned_agent_id", "")),
            objective=str(t.get("objective", "")),
            target_service=str(t.get("target_service", "orders-api-sandbox")),
            time_range=str(t.get("time_range", "15m")),
            required_tools=list(t.get("required_tools") or []),
            task_version=int(t.get("task_version", 1)),
        )
        if fp in seen:
            deduped += 1
            continue
        seen.add(fp)
        item = dict(t)
        item["fingerprint"] = fp
        kept.append(item)
    return kept, deduped
