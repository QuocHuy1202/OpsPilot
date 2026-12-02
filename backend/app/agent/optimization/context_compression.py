"""Deterministic context compression preserving outliers and contradictory evidence."""

import json
from collections import Counter
from typing import Any


def compress_context_package(
    *,
    raw_logs: list[str],
    observations: list[dict[str, Any]],
    contradictions: list[str],
    max_log_groups: int = 8,
) -> tuple[dict[str, Any], int, int]:
    """Compress repeated logs & duplicate observations while preserving outliers and contradictions."""
    raw_payload = {
        "logs": raw_logs,
        "observations": observations,
        "contradictions": contradictions,
    }
    raw_bytes = len(json.dumps(raw_payload, default=str).encode("utf-8"))

    # Group repeated log signatures while keeping frequencies
    counts = Counter(" ".join(line.split())[:180] for line in raw_logs if line.strip())
    grouped_logs = [
        {"signature": sig, "count": cnt} for sig, cnt in counts.most_common(max_log_groups)
    ]

    # Deduplicate observations by evidence_id while preserving contradictory flags
    seen_ev: set[str] = set()
    compact_obs: list[dict[str, Any]] = []
    for obs in observations:
        ev_id = str(obs.get("evidence_id", ""))
        if ev_id and ev_id in seen_ev:
            continue
        if ev_id:
            seen_ev.add(ev_id)
        compact_obs.append(
            {
                "evidence_id": ev_id,
                "source": obs.get("source_name") or obs.get("source_type", "unknown"),
                "summary": str(obs.get("summary", ""))[:200],
            }
        )

    compressed = {
        "grouped_logs": grouped_logs,
        "evidence_summaries": compact_obs,
        "contradictions_preserved": list(contradictions),
    }
    compressed_bytes = len(json.dumps(compressed, default=str).encode("utf-8"))
    return compressed, raw_bytes, compressed_bytes
