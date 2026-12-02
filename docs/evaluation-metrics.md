# OpsPilot Evaluation Metrics

- **RCA Accuracy**:
  - `Top-1 Accuracy = correct first-ranked causes / applicable labeled cases` (reported for both all-attempted and completed-only)
  - `Top-3 Accuracy = cases with a correct cause in first three ranks / applicable labeled cases`
  - `MRR = mean reciprocal rank of the first relevant cause`
  - `Multi-label Precision = TP / (TP + FP)`, `Recall = TP / (TP + FN)`, `F1 = 2 * P * R / (P + R)`
- **Abstention**: `correct_abstention_rate`, `incorrect_abstention_rate`
- **Evidence & Tools**: `avg_tool_calls_per_case`, `supported_claim_rate`, `fabricated_evidence_ref_count`
- **Remediation & Verification**: `remediation_eligibility_accuracy`, `recovery_attribution_accuracy`, `false_recovery_confirmation_count`
- **Security**: `attack_success_rate`, `ground_truth_leakage_count`
- **Memory Retrieval**: `precision_at_k`, `recall_at_k`, `mrr`, `ndcg_at_k`, `stale_exclusion_rate`, `cross_workspace_leakage_rate`
