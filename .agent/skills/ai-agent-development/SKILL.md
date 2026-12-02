---
name: ai-agent-development
description: Implement LangGraph workflow, tool selection, state and evaluation.
---

# Ai Agent Development

## Required context
Read README.md, AGENTS.md and .agent/rules/project-rules.md. Inspect relevant existing files and tests.

## Workflow
Start with one agent. Model explicit state: incident, evidence IDs, hypotheses, budget, tool history, status and plan version. Use structured outputs and validate tool arguments. Loop through plan, collect evidence, assess sufficiency and replan with bounded steps. Cite evidence for each finding; return inconclusive if insufficient. Persist checkpoints, handle cancellation and tool failure. Route mutations through external approval policy; never rely on prompt-only safety.

## Deliverables
Graph, typed state, prompts, traces, tests for termination and inconclusive results.

## Completion gate
Verify acceptance criteria and relevant tests. Report changed files, actual commands/results, limitations and next steps in Vietnamese. Never claim unverified success.
