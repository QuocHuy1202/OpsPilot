"""Shared evidence provenance validation and deduplication helpers."""

from typing import Any


def validate_evidence_references(
    *,
    findings: list[dict[str, Any]],
    evidence_records: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Deterministically verify that every claim references existing evidence IDs."""
    valid_ids = {str(ev.get("evidence_id")) for ev in evidence_records if ev.get("evidence_id")}
    supported: list[str] = []
    unsupported: list[str] = []

    for finding in findings:
        for claim in finding.get("findings") or []:
            stmt = str(claim.get("statement", ""))
            refs = [str(r) for r in (claim.get("evidence_refs") or [])]
            if refs and all(r in valid_ids for r in refs):
                supported.append(stmt)
            else:
                unsupported.append(stmt)

    return supported, unsupported
