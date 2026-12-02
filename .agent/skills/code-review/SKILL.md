---
name: code-review
description: Review changes for correctness, security and maintainability.
---

# Code Review

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Inspect diff against requirements and existing conventions. Prioritize authorization, data leakage, concurrency, approval bypass, unbounded loops and regressions. Check tests and migration compatibility. Report findings by severity with file and line references, impact and suggested fix. Distinguish verified defects from hypotheses; do not silently rewrite unrelated code.

## Deliverables
Prioritized findings, test evidence and remaining risks.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
