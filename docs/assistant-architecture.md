# OpsPilot Conversational Assistant Architecture

## Overview

The Assistant (`backend/app/assistant/`) sits above OpsPilot's existing LangGraph, `ToolExecutionGateway`, RCA, Remediation, Verification, and Operational Memory subsystems.

## Request Flow

1. User submits a message to `POST /api/v1/workspaces/{workspace_id}/assistant/conversations/{conversation_id}/messages` (with optional `idempotency_key`).
2. `intent_router.py` classifies the message (`19` typed intents) and records `intent_provenance` (`DETERMINISTIC_ROUTER` vs `RUNTIME_SEMANTIC_INTERPRETATION`).
3. `workflow_router.py` routes to the smallest appropriate workflow:
   - Health/metrics/logs/traces/commits/slow SQL -> `ToolExecutionGateway` (single read-only tool).
   - Incident investigation -> creates `Incident` + `Investigation` and enqueues LangGraph (or enters `WAITING_FOR_USER` for `antigravity_interactive`).
   - Remediation/approvals -> queries `RemediationApprovalRecord` and links to `/approvals` (never executes mutations from chat).
4. `context_builder.py` assembles bounded recent turns (`<= 8`), conversation summary, and separate `verified_operational_memory` (`MemoryRecordDB`).
5. Events are persisted in `assistant_events` for authenticated SSE streaming with `Last-Event-ID` recovery.
