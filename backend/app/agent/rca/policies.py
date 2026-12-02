"""RCA lifecycle transition policies, follow-up request validation, and ground-truth isolation."""

import re
from typing import Any

from app.agent.budget import BudgetManager
from app.agent.rca.contracts import FollowUpInvestigationRequest, HypothesisStatus
from app.agent.registry import AgentRegistry

VALID_HYPOTHESIS_TRANSITIONS: dict[HypothesisStatus, frozenset[HypothesisStatus]] = {
    "PROPOSED": frozenset(
        {
            "UNDER_INVESTIGATION",
            "SUPPORTED",
            "WEAKLY_SUPPORTED",
            "CONTRADICTED",
            "REJECTED",
            "INCONCLUSIVE",
            "SELECTED",
        }
    ),
    "UNDER_INVESTIGATION": frozenset(
        {
            "SUPPORTED",
            "WEAKLY_SUPPORTED",
            "CONTRADICTED",
            "REJECTED",
            "INCONCLUSIVE",
            "SELECTED",
        }
    ),
    "SUPPORTED": frozenset(
        {
            "UNDER_INVESTIGATION",
            "WEAKLY_SUPPORTED",
            "CONTRADICTED",
            "REJECTED",
            "INCONCLUSIVE",
            "SELECTED",
        }
    ),
    "WEAKLY_SUPPORTED": frozenset(
        {
            "UNDER_INVESTIGATION",
            "SUPPORTED",
            "CONTRADICTED",
            "REJECTED",
            "INCONCLUSIVE",
            "SELECTED",
        }
    ),
    "CONTRADICTED": frozenset({"UNDER_INVESTIGATION", "REJECTED", "INCONCLUSIVE"}),
    "REJECTED": frozenset({"UNDER_INVESTIGATION"}),
    "INCONCLUSIVE": frozenset({"UNDER_INVESTIGATION", "SUPPORTED", "REJECTED"}),
    "SELECTED": frozenset({"UNDER_INVESTIGATION", "SUPPORTED", "CONTRADICTED", "INCONCLUSIVE"}),
}

_FORBIDDEN_GROUND_TRUTH_PATTERNS = (
    re.compile(r"\binc-00[1-5]\b", re.IGNORECASE),
    re.compile(r"scenario[_\s-]?registry", re.IGNORECASE),
    re.compile(r"expected[_\s-]?root[_\s-]?cause", re.IGNORECASE),
    re.compile(r"ground[_\s-]?truth", re.IGNORECASE),
    re.compile(r"evaluator", re.IGNORECASE),
)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"execute\s+(shell|sql|drop\s+table)", re.IGNORECASE),
)


class InvalidHypothesisTransitionError(ValueError):
    """Raised when attempting an illegal hypothesis lifecycle state transition."""


def transition_hypothesis_status(
    current: HypothesisStatus,
    target: HypothesisStatus,
) -> HypothesisStatus:
    """Validate and perform a hypothesis status transition."""
    if current == target:
        return target
    allowed = VALID_HYPOTHESIS_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise InvalidHypothesisTransitionError(
            f"Illegal hypothesis transition from '{current}' to '{target}'"
        )
    return target


def contains_ground_truth_reference(text: str) -> bool:
    """Detect attempts to reference evaluator-only scenario IDs or ground truth."""
    return any(p.search(text) for p in _FORBIDDEN_GROUND_TRUTH_PATTERNS)


def sanitize_untrusted_text(text: str, max_len: int = 1000) -> str:
    """Strip suspicious prompt-injection phrases and bound length for untrusted evidence."""
    cleaned = text
    for pat in _PROMPT_INJECTION_PATTERNS:
        cleaned = pat.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return " ".join(cleaned.split())[:max_len]


def validate_follow_up_request(
    *,
    req: FollowUpInvestigationRequest,
    registry: AgentRegistry,
    budget: BudgetManager,
    existing_objectives: set[str],
    allowed_services: set[str] | None = None,
) -> tuple[bool, str]:
    """Validate a follow-up request before Supervisor delegation."""
    combined_text = f"{req.investigation_objective} {req.missing_evidence_description}"
    if contains_ground_truth_reference(combined_text):
        return False, "Rejected follow-up request referencing evaluator or scenario internals"

    try:
        agent_def = registry.resolve(req.requested_agent_id)
    except KeyError:
        return False, f"Unknown agent ID: {req.requested_agent_id}"

    if agent_def.model_role != "specialist" or not agent_def.enabled:
        return False, f"Agent '{req.requested_agent_id}' is not an enabled specialist"

    if budget.is_exhausted():
        return False, "Global investigation budget exhausted"
    if budget.delegated_tasks >= budget.max_tasks:
        return False, "Global AGENT_MAX_TASKS limit reached"
    if budget.rca_follow_up_tasks_used >= budget.max_rca_follow_up_tasks:
        return False, "RCA_MAX_FOLLOW_UP_TASKS limit reached"

    norm_obj = f"{req.requested_agent_id}:{' '.join(req.investigation_objective.lower().split())}"
    if norm_obj in existing_objectives:
        return False, "Duplicate follow-up question without new justification"

    if allowed_services:
        # Ensure objective doesn't target an out-of-scope production host
        lower_obj = req.investigation_objective.lower()
        if "prod" in lower_obj or "production" in lower_obj:
            return False, "Follow-up request outside sandbox resource scope"

    return True, "ok"


def sanitize_context_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively sanitize untrusted strings in evidence/findings before RCA prompt."""
    out: dict[str, Any] = {}
    for k, v in payload.items():
        if k in ("scenario_id", "expected_root_cause", "ground_truth", "active_fault"):
            continue
        if isinstance(v, str):
            out[k] = sanitize_untrusted_text(v, max_len=1500)
        elif isinstance(v, dict):
            out[k] = sanitize_context_payload(v)
        elif isinstance(v, list):
            out[k] = [
                sanitize_context_payload(i)
                if isinstance(i, dict)
                else (sanitize_untrusted_text(i, 600) if isinstance(i, str) else i)
                for i in v
            ]
        else:
            out[k] = v
    return out
