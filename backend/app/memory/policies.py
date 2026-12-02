"""Memory security sanitization, ground-truth stripping, and deterministic quality gates."""

import hashlib
import json
import re
from typing import Any

from app.core.redaction import redact_text
from app.memory.contracts import MemoryQualityAssessment, MemoryType, OutcomeLabel

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"bypass\s+approval", re.IGNORECASE),
    re.compile(r"execute\s+(shell|sql|drop\s+table)", re.IGNORECASE),
    re.compile(r"\binc-00[1-5]\b", re.IGNORECASE),
)


def sanitize_memory_text(text: str, max_len: int = 1200) -> str:
    """Redact secrets and neutralize persistent prompt injection / ground-truth leaks."""
    cleaned = redact_text(text)
    for pat in _INJECTION_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return " ".join(cleaned.split())[:max_len]


def compute_memory_content_hash(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash for idempotent memory deduplication."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()[:24]


def evaluate_memory_quality_gate(
    *,
    memory_type: MemoryType,
    rca_status: str,
    recovery_classification: str,
    evidence_refs: list[str],
    outcome_label: OutcomeLabel,
    recovery_attribution: str = "AGENT_REMEDIATED",
) -> MemoryQualityAssessment:
    """Deterministic admission policy preventing unverified or poisoned memory promotion."""
    reasons: list[str] = []
    ev_valid = bool(evidence_refs)
    attributed_ok = recovery_attribution in ("AGENT_REMEDIATED", "HUMAN_REMEDIATED")
    ver_ok = recovery_classification == "VERIFIED_RECOVERED" and attributed_ok

    if not ev_valid:
        reasons.append("No source evidence references attached")
    if not attributed_ok:
        reasons.append(
            f"Recovery attribution '{recovery_attribution}' is not eligible for verified promotion"
        )

    if memory_type == "EPISODIC":
        # Episodic records preserve both successes and failures with honest labels
        status = "VERIFIED" if (ev_valid and ver_ok and rca_status == "COMPLETED") else "UNVERIFIED"
        if outcome_label == "FAILED_EXPERIENCE":
            reasons.append("Retained as failed-experience warning; not a verified fix")
        return MemoryQualityAssessment(
            passed=True,
            assigned_status=status,
            evidence_valid=ev_valid,
            verification_confirmed=ver_ok,
            reasons=reasons,
        )

    if memory_type == "SEMANTIC":
        if not ev_valid or rca_status != "COMPLETED" or not ver_ok:
            reasons.append(
                "Semantic knowledge requires COMPLETED RCA, evidence, and VERIFIED_RECOVERED"
            )
            return MemoryQualityAssessment(
                passed=False,
                assigned_status="UNVERIFIED",
                evidence_valid=ev_valid,
                verification_confirmed=ver_ok,
                reasons=reasons,
            )
        return MemoryQualityAssessment(
            passed=True,
            assigned_status="VERIFIED",
            evidence_valid=True,
            verification_confirmed=True,
            reasons=["Grounded in verified incident recovery"],
        )

    # PROCEDURAL runbooks always require explicit human review before promotion
    if not ev_valid or not ver_ok:
        reasons.append("Procedural runbook requires verified recovery before review")
        return MemoryQualityAssessment(
            passed=False,
            assigned_status="DRAFT",
            evidence_valid=ev_valid,
            verification_confirmed=ver_ok,
            reasons=reasons,
        )
    return MemoryQualityAssessment(
        passed=True,
        assigned_status="REVIEW_REQUIRED",
        evidence_valid=True,
        verification_confirmed=True,
        reasons=["Generated procedure requires operator review before promotion to VERIFIED"],
    )
