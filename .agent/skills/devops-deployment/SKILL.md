---
name: devops-deployment
description: Configure Docker Compose, CI and local deployment.
---

# Devops Deployment

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Use reproducible dependency locks and minimal non-root images. Define health checks, startup dependencies, persistent volumes and environment templates without secrets. Keep sandbox isolated from host and production. Add CI lint, typecheck, tests and build. Document setup, migration, seed, smoke test and shutdown commands. Never deploy or expose services publicly without approval.

## Deliverables
Compose configuration, CI workflow, environment template and verified smoke test.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
