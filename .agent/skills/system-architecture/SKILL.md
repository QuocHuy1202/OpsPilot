---
name: system-architecture
description: Design service boundaries, interfaces and architectural changes.
---

# System Architecture

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Use FastAPI API, Celery worker, LangGraph, PostgreSQL, Redis and React as specified. Separate domain, application, infrastructure and transport concerns without unnecessary layers. Define contracts and dependency direction before implementation. Keep policy enforcement outside the LLM. Record significant tradeoffs in an ADR; include failure modes, isolation and migration strategy.

## Deliverables
Architecture diagram, contracts, ADR and integration tests.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
