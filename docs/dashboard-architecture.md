# OpsPilot Dashboard Architecture (Phase 8)

## Overview
The Phase 8 Dashboard connects the React 19 + TypeScript + Vite + Tailwind CSS v4 frontend to workspace-scoped FastAPI aggregation and SSE endpoints.

## Navigation & Shell
`frontend/src/components/Layout.tsx` organizes routes into five operational groups:
- **OPERATIONS**: Overview (`/`), Incidents (`/incidents`), Investigations (`/investigations`), Approvals (`/approvals`, with live pending badge)
- **OBSERVABILITY**: Services (`/services`), Logs (`/logs`), Metrics (`/metrics`), Traces (`/traces`)
- **INTELLIGENCE**: Agent Studio (`/agent-studio`), Memory & Runbooks (`/memory`), Analytics & Cost (`/analytics`)
- **DEVELOPMENT**: Sandbox Lab (`/sandbox`), Tools & MCP (`/tools`)
- **ADMINISTRATION**: Workspaces (`/workspaces`), Projects (`/projects`), Settings (`/settings`)

## Real-Time Streaming (`useInvestigationStream`)
`frontend/src/lib/use-investigation-stream.ts` streams `/api/v1/workspaces/{workspace_id}/investigations/{investigation_id}/events` via `fetch()` + `ReadableStream` with `Authorization: Bearer ...` and `Last-Event-ID` headers, bounded exponential backoff, and sequence-based deduplication.
