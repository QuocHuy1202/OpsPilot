# ADR-0002: Observability with OpenTelemetry and PostgreSQL

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
OpsPilot must track trace IDs, agent runs, steps, tool calls, token usage, estimated cost, latency, execution status, and errors. Running a full self-hosted Langfuse stack (ClickHouse, MinIO, Redis, Postgres) in local Docker Compose adds heavy resource overhead and operational complexity for MVP.

## Decision
- Use **OpenTelemetry** + **PostgreSQL** (`agent_runs`, `agent_steps`, `tool_calls`, `audit_logs`) as the primary MVP observability backend.
- Use structured JSON logging with correlation/trace IDs across API, worker, and sandbox services.
- Enforce redaction before persisting logs, model inputs, tool outputs, and traces so API keys, credentials, and sensitive data are never stored.
- Include **Langfuse** only as an optional Docker Compose profile (`--profile langfuse`); core application functionality must operate without Langfuse.

## Consequences
- **Positive:** Fast, lightweight local Docker Compose startup; all trace/cost/latency metrics are queryable in PostgreSQL for the React dashboard and evaluation runner.
- **Negative:** Advanced prompt management or external trace UI features from Langfuse are deferred unless the optional profile is enabled.
