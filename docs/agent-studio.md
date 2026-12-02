# OpsPilot Agent Studio

## Static Architecture vs Runtime Execution
`AgentStudioPage.tsx` and `InvestigationsPage.tsx` render `AgentGraphCanvas.tsx` backed by `@xyflow/react` and `GET /api/v1/workspaces/{workspace_id}/investigations/{investigation_id}/graph`.

- **Static Architecture Preview (`is_static_preview: true`)**: Shown when no specialist tasks have executed yet, displaying the registered Supervisor and specialist contracts.
- **Execution View (`is_static_preview: false`)**: Displays live/persisted `InvestigationTaskRecord`, `RCAReportRecord`, `RemediationPlanRecord`, and `VerificationRunRecord` nodes, tool/token counts, and edge statuses.
- Clicking any node opens the **Node Inspector** with status, execution mode, tool call count, evidence count, token usage, and allowed tools.
