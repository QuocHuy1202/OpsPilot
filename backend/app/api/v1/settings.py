"""Non-secret runtime policy and LLM configuration status endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.db.models import User
from app.schemas.settings import PolicySettingsOut

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/policy", response_model=PolicySettingsOut)
async def get_policy_settings(
    _current_user: Annotated[User, Depends(get_current_user)],
) -> PolicySettingsOut:
    """Return non-secret policy, budget, and provider configuration."""
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()
    llm_configured = bool(settings.llm_model) and (
        bool(settings.llm_api_key) or provider in ("ollama", "ollama_chat")
    )
    return PolicySettingsOut(
        app_env=settings.app_env,
        allow_self_approval=settings.allow_self_approval,
        require_approval_for_mutations=settings.require_approval_for_mutations,
        allow_production_mutations=settings.allow_production_mutations,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        eval_llm_model=settings.eval_llm_model,
        llm_configured=llm_configured,
        max_tool_calls=settings.max_tool_calls,
        max_iterations=settings.max_iterations,
        investigation_timeout_seconds=settings.investigation_timeout_seconds,
        max_run_tokens=settings.max_run_tokens,
        max_run_cost_usd=settings.max_run_cost_usd,
        langfuse_enabled=settings.langfuse_enabled,
    )
