---
name: testing-evaluation
description: Write tests and benchmark agent quality, safety and cost.
---

# Testing Evaluation

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Use deterministic unit tests, mocked external APIs only in tests, integration tests against local services and scenario-based evaluation. Cover slow query, HTTP 500, container crash, Redis pressure and failed deployment using labeled fixtures. Measure root cause accuracy, evidence correctness, task success, latency, cost and unauthorized action rate. Include ambiguous and injection cases. Separate benchmark targets from actual measurements; record model and dataset versions.

## Deliverables
Test suite, reproducible evaluation command, results and failure analysis.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
