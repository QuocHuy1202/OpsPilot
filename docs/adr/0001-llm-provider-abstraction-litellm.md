# ADR-0001: LLM Provider Abstraction via LiteLLM

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
OpsPilot requires model portability across OpenAI (default), Gemini, Anthropic, Ollama, and OpenRouter without coupling agent workflow or business logic to a single SDK. We also need separate model configurations for development and evaluation, cost optimization via mini-tier models supporting tool calling and structured output, and strict budget/timeout/retry controls.

## Decision
- Use **OpenAI** as the default provider and **LiteLLM** as the provider abstraction layer inside `backend/app/agent/llm.py`.
- Configure provider, model IDs (`LLM_MODEL`, `EVAL_LLM_MODEL`), API base, API key, timeout, retry count, and token/cost budgets exclusively via environment variables—never hardcoding credentials or model IDs in source code.
- Expose a clean internal `LLMGateway` interface so switching providers requires only environment configuration.
- Do not implement or test all providers in the MVP; only the LiteLLM adapter and OpenAI default are required for MVP.

## Consequences
- **Positive:** Zero vendor lock-in in `AgentState` and LangGraph nodes; easy cost optimization by routing dev vs. eval to different models.
- **Negative:** LiteLLM adds a dependency and requires careful pinning and error mapping to OpsPilot's typed error codes (`TIMEOUT`, `UNAVAILABLE`, `BUDGET_EXCEEDED`).
