# Temporal & Causal Analysis

## Temporal Analysis (`temporal_analysis.py`)
`build_incident_timeline()` normalizes all timestamps to UTC and distinguishes:
- `OBSERVED` timestamps (event/deployment/commit timestamps inside observations)
- `COLLECTED` timestamps (when the tool retrieved the evidence)
- `INCIDENT_METADATA` (`opened_at`)

Events are sorted chronologically without inventing historical observations outside provider retention windows.

## Causal Graph (`causal_graph.py`)
Supported node types: `ROOT_CAUSE`, `TRIGGER`, `CONTRIBUTING_FACTOR`, `SYSTEM_EFFECT`, `SYMPTOM`, `BUSINESS_IMPACT`, `UNKNOWN`.
Supported edge types: `CAUSES`, `CONTRIBUTES_TO`, `TRIGGERS`, `CORRELATES_WITH`, `EXPLAINS`.

`validate_causal_graph()` enforces:
- All node/edge `evidence_refs` exist in collected `evidence_records`.
- Self-referential edges are rejected.
- Cycles are detected via DFS and flagged explicitly (`has_feedback_loop=True`) with uncertainty notes rather than silently forcing invalid ordering.
