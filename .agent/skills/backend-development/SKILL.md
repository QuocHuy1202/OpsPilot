---
name: backend-development
description: Implement FastAPI endpoints, services and background jobs.
---

# Backend Development

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Use Pydantic schemas and typed service interfaces; follow existing repository conventions. Enforce authentication and project-scoped authorization at every boundary. Use transactional writes and idempotency for incident creation and jobs. Return stable error codes; never leak stack traces. Keep long agent runs in workers, not request handlers. Use bounded retries and persist run status.

## Deliverables
Endpoints, schemas, service tests, authorization tests and API documentation.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
