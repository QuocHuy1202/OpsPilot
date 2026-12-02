# ADR-0006: Hierarchical Multi-Agent Architecture via LangGraph

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
The original specification proposed a single-agent LangGraph loop before multi-agent orchestration. For OpsPilot Phase 4, the project owner explicitly approved transitioning to a **Hierarchical Multi-Agent (Supervisor–Worker) architecture** using LangGraph to provide domain specialization (Metrics, Log, Database, Code, Service, Critic), bounded parallel execution, dynamic replanning, and deterministic evidence validation.

## Decision
- Adopt a **Supervisor–Worker** hierarchical multi-agent architecture orchestrated by **LangGraph**:
  - Central **Supervisor Agent** (`supervisor`) plans, delegates, detects duplicates/contradictions, triggers replanning, invokes Critic review, and terminates on sufficiency or budget limits.
  - Five read-only **Specialist Agents** (`metrics_agent`, `log_agent`, `database_agent`, `code_agent`, `service_agent`) each restricted to its own tool allowlist and executing all tool calls through `ToolExecutionGateway`.
  - **Critic Agent** (`critic_agent`) reviewing collected evidence, identifying unsupported claims/contradictions/gaps, and returning structured verdicts (`ACCEPT`, `REQUEST_MORE_EVIDENCE`, `CONTRADICTORY_EVIDENCE`, `INSUFFICIENT_EVIDENCE`).
  - Future extension interfaces reserved for **Root Cause Agent** (Phase 5), **Remediation Agent** (Phase 6), and **Verification Agent** (Phase 7).
- Prohibit unrestricted agent-to-agent conversations and recursive worker spawning; all delegation passes through the Supervisor.
- Persist LangGraph checkpoints in PostgreSQL (`langgraph-checkpoint-postgres`) and execute investigations durably in a dedicated background worker service (`worker`) backed by Redis + PostgreSQL.

## Consequences
- **Positive:** Clear separation of domain concerns, bounded parallel evidence collection, deterministic evidence-reference validation, and durable checkpoint recovery.
- **Negative:** Higher orchestration and budget coordination complexity, mitigated by a concurrency-safe `BudgetManager` and strict per-agent allowlists.
