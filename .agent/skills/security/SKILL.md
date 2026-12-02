---
name: security
description: Review permissions, secrets, sandbox and prompt injection risks.
---

# Security

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Threat-model each trust boundary. Deny by default; enforce authorization independent of LLM output. Redact credentials and personal data before persistence or model calls. Sandbox with non-root user, resource limits, restricted network and no host socket. Validate exact approval scope and expiry; prevent replay. Reject path traversal, SSRF and unsafe tool arguments. Never use real production credentials in tests.

## Deliverables
Threat model, security controls, negative tests and residual risk report.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
