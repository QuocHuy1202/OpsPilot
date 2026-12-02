# Hypothesis Lifecycle & Management

## Hypothesis Model
Each `Hypothesis` tracks:
- Identity & scope: `hypothesis_id`, `fingerprint`, `category`, `affected_service`, `affected_resource`
- Cause & symptoms: `title`, `description`, `proposed_cause`, `expected_symptoms`, `causal_explanation`, `alternative_explanations`
- Evidence mapping: `supporting_evidence_ids`, `opposing_evidence_ids`, `missing_evidence`
- Assessment: `support_score` (heuristic `[0, 100]`), `confidence_level`, `status`, `revision`

## Valid Statuses & Transitions
Supported statuses:
- `PROPOSED`
- `UNDER_INVESTIGATION`
- `SUPPORTED`
- `WEAKLY_SUPPORTED`
- `CONTRADICTED`
- `REJECTED`
- `INCONCLUSIVE`
- `SELECTED`

Transitions are enforced by `transition_hypothesis_status()` in `backend/app/agent/rca/policies.py`. Illegal transitions (e.g., `CONTRADICTED -> SELECTED`) raise `InvalidHypothesisTransitionError`.

## Deduplication & Revision History
`merge_and_deduplicate_hypotheses()` computes a normalized SHA-256 fingerprint over `(category, affected_service, affected_resource, proposed_cause)` so repeated investigation rounds update existing hypotheses and append immutable `HypothesisRevision` records rather than creating duplicates.
