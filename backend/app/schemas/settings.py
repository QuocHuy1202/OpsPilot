"""Non-secret runtime policy and configuration status schema."""

from pydantic import BaseModel


class PolicySettingsOut(BaseModel):
    """Publicly readable non-secret policy and provider configuration."""

    app_env: str
    allow_self_approval: bool
    require_approval_for_mutations: bool
    allow_production_mutations: bool
    llm_provider: str
    llm_model: str
    eval_llm_model: str
    llm_configured: bool
    max_tool_calls: int
    max_iterations: int
    investigation_timeout_seconds: int
    max_run_tokens: int
    max_run_cost_usd: float
    langfuse_enabled: bool
