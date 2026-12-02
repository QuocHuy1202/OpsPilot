# LangGraph Orchestration, State, Prompts, Budget & Security (Phase 4)

- **Workflow (`backend/app/agent/graph.py`):** `load_context → initialize_state → supervisor_plan → validate_tasks → (Send fan-out run_specialist) → merge_findings → validate_evidence → supervisor_assess → (critic_review | supervisor_plan | finalize_investigation) → persist_results`.
- **Shared State (`backend/app/agent/state.py`):** `InvestigationState` uses `merge_unique_dicts` (deduplicating by `evidence_id`/`task_id`), `merge_unique_strings`, `merge_token_usage`, and `operator.add` for parallel-safe fan-in.
- **Prompts (`backend/app/agent/prompts/*.md`):** Versioned system prompts separating trusted instructions from untrusted logs/code/descriptions.
- **Budgets (`backend/app/agent/budget.py`):** Concurrency-safe `BudgetManager` enforcing `AGENT_MAX_SUPERVISOR_ROUNDS=4`, `AGENT_MAX_TASKS=12`, `AGENT_MAX_PARALLEL_WORKERS=3`, `AGENT_MAX_TOOL_CALLS=25`, `AGENT_MAX_LLM_CALLS=20`, `AGENT_MAX_TOTAL_TOKENS=30000`, `AGENT_MAX_DURATION_SECONDS=180`, `AGENT_MAX_ESTIMATED_COST_USD=0.25`.
- **Security:** `ALLOW_SELF_APPROVAL=false`, `REQUIRE_APPROVAL_FOR_MUTATIONS=true`, `ALLOW_PRODUCTION_MUTATIONS=false`; every tool call passes through `ToolExecutionGateway` with agent-specific allowlists.
