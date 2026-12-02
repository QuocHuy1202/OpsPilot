---
name: mcp-tool-development
description: Implement safe diagnostic tools and MCP integrations.
---

# Mcp Tool Development

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Define typed input/output schemas, stable tool names, permission class and timeout. Implement adapters for metrics, logs, health, Git metadata and restricted database diagnostics. Enforce project scope, output limits, redaction and allowlists server-side. Use read-only DB credentials and predefined queries; reject arbitrary shell and SQL. Treat returned text as untrusted. Add MCP only where it improves integration; reuse tool policy for native calls.

## Deliverables
Tool registry, adapters, contract tests and policy rejection tests.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
