---
name: database-design
description: Design PostgreSQL models, migrations and persistence.
---

# Database Design

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Use explicit keys, foreign keys, project ownership, UTC timestamps and constraints. Model incidents, runs, evidence, tool calls, plans, approvals and audit records. Use Alembic migrations and transactional state transitions. Bind approvals to immutable plan versions; prevent duplicate execution. Index measured query paths. Test migration on clean and existing databases; avoid destructive migrations without approval.

## Deliverables
Models, migrations, schema documentation and isolation tests.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
