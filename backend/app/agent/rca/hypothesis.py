"""Hypothesis deduplication, revision tracking, and lifecycle management."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from app.agent.rca.contracts import Hypothesis, HypothesisRevision, HypothesisStatus
from app.agent.rca.policies import transition_hypothesis_status


def compute_hypothesis_fingerprint(
    *,
    category: str,
    affected_service: str,
    affected_resource: str,
    proposed_cause: str,
) -> str:
    """Compute a normalized deterministic fingerprint to deduplicate competing hypotheses."""
    payload = {
        "category": category.strip().lower(),
        "affected_service": affected_service.strip().lower(),
        "affected_resource": affected_resource.strip().lower(),
        "proposed_cause": " ".join(proposed_cause.lower().split()),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def merge_and_deduplicate_hypotheses(
    *,
    existing: list[Hypothesis],
    incoming: list[Hypothesis],
    max_hypotheses: int = 6,
) -> tuple[list[Hypothesis], list[HypothesisRevision]]:
    """Merge new or revised hypotheses into existing list while preserving revision history."""
    by_fp: dict[str, Hypothesis] = {}
    ordered: list[Hypothesis] = []
    revisions: list[HypothesisRevision] = []
    now = datetime.now(UTC)

    for h in existing:
        fp = h.fingerprint or compute_hypothesis_fingerprint(
            category=h.category,
            affected_service=h.affected_service,
            affected_resource=h.affected_resource,
            proposed_cause=h.proposed_cause,
        )
        h_copy = h.model_copy(update={"fingerprint": fp})
        by_fp[fp] = h_copy
        ordered.append(h_copy)

    for inc in incoming:
        fp = inc.fingerprint or compute_hypothesis_fingerprint(
            category=inc.category,
            affected_service=inc.affected_service,
            affected_resource=inc.affected_resource,
            proposed_cause=inc.proposed_cause,
        )
        if fp in by_fp:
            prev = by_fp[fp]
            new_status: HypothesisStatus = prev.status
            if inc.status != prev.status:
                new_status = transition_hypothesis_status(prev.status, inc.status)
            new_rev = prev.revision + 1
            updated = prev.model_copy(
                update={
                    "description": inc.description or prev.description,
                    "supporting_evidence_ids": sorted(
                        set(prev.supporting_evidence_ids + inc.supporting_evidence_ids)
                    ),
                    "opposing_evidence_ids": sorted(
                        set(prev.opposing_evidence_ids + inc.opposing_evidence_ids)
                    ),
                    "missing_evidence": inc.missing_evidence,
                    "causal_explanation": inc.causal_explanation or prev.causal_explanation,
                    "alternative_explanations": sorted(
                        set(prev.alternative_explanations + inc.alternative_explanations)
                    ),
                    "confidence_level": inc.confidence_level,
                    "support_score": inc.support_score,
                    "status": new_status,
                    "revision": new_rev,
                    "updated_at": now,
                }
            )
            by_fp[fp] = updated
            idx = next(
                i for i, item in enumerate(ordered) if item.hypothesis_id == prev.hypothesis_id
            )
            ordered[idx] = updated
            revisions.append(
                HypothesisRevision(
                    hypothesis_id=prev.hypothesis_id,
                    revision=new_rev,
                    previous_status=prev.status,
                    new_status=new_status,
                    support_score=updated.support_score,
                    reason="Hypothesis updated with newly assessed evidence",
                    changed_at=now,
                )
            )
        else:
            if len(ordered) >= max_hypotheses:
                continue
            hid = inc.hypothesis_id or f"hyp_{uuid4().hex[:10]}"
            created = inc.model_copy(
                update={
                    "hypothesis_id": hid,
                    "fingerprint": fp,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            by_fp[fp] = created
            ordered.append(created)
            revisions.append(
                HypothesisRevision(
                    hypothesis_id=hid,
                    revision=1,
                    previous_status=None,
                    new_status=created.status,
                    support_score=created.support_score,
                    reason="Initial hypothesis proposed",
                    changed_at=now,
                )
            )

    return ordered, revisions
