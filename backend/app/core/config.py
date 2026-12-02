"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for OpsPilot backend services."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_host: str = "0.0.0.0"  # noqa: S104
    app_port: int = 8000
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:15173,http://localhost:13000"

    # Security & approval policy (fail-closed defaults)
    jwt_secret_key: str = Field(default="CHANGE_ME_DEV_ONLY_UNSAFE_SECRET_KEY_32B", repr=False)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    webhook_signing_secret: str = Field(default="CHANGE_ME_WEBHOOK_SECRET", repr=False)
    internal_sandbox_token: str = Field(default="CHANGE_ME_SANDBOX_TOKEN", repr=False)

    allow_self_approval: bool = False
    require_approval_for_mutations: bool = True
    allow_production_mutations: bool = False

    # Databases & queue
    database_url: str = Field(
        default="postgresql+asyncpg://opspilot:CHANGE_ME@postgres:5432/opspilot",
        repr=False,
    )
    sandbox_database_url: str = Field(
        default="postgresql+asyncpg://sandbox:CHANGE_ME@sandbox-postgres:5432/orders_sandbox",
        repr=False,
    )
    sandbox_readonly_database_url: str = Field(
        default="postgresql+asyncpg://sandbox_readonly:CHANGE_ME@sandbox-postgres:5432/orders_sandbox",
        repr=False,
    )
    redis_url: str = "redis://redis:6379/0"

    # Development-only seed credentials (never production defaults)
    dev_seed_investigator_email: str = "investigator@opspilot.local"
    dev_seed_investigator_password: str = Field(default="", repr=False)
    dev_seed_approver_email: str = "approver@opspilot.local"
    dev_seed_approver_password: str = Field(default="", repr=False)

    # LLM configuration (via LiteLLM)
    llm_provider: str = "openai"
    llm_model: str = ""
    eval_llm_model: str = ""
    llm_api_base: str = ""
    llm_api_key: str = Field(default="", repr=False)
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2

    # Agent budgets
    max_tool_calls: int = 15
    max_iterations: int = 8
    tool_timeout_seconds: int = 15
    investigation_timeout_seconds: int = 120
    max_run_tokens: int = 20000
    max_run_cost_usd: float = 0.25

    # Multi-Agent Core (Phase 4)
    agent_supervisor_model: str = ""
    agent_specialist_model: str = ""
    agent_critic_model: str = ""
    agent_rca_model: str = ""
    agent_remediation_model: str = ""
    agent_verification_model: str = ""
    agent_temperature: float = 0.1
    agent_max_supervisor_rounds: int = 12
    agent_max_tasks: int = 12
    agent_max_parallel_workers: int = 3
    agent_max_tool_calls: int = 25
    agent_max_llm_calls: int = 24
    agent_max_total_tokens: int = 30000
    agent_max_duration_seconds: int = 180
    agent_max_estimated_cost_usd: float = 0.25

    # Root Cause Analysis (Phase 5)
    rca_max_rounds: int = 3
    rca_max_hypotheses: int = 6
    rca_max_follow_up_tasks: int = 4
    rca_max_llm_calls: int = 6
    rca_max_context_tokens: int = 12000

    # Remediation & Approval (Phase 6)
    remediation_max_candidates: int = 3
    remediation_max_plan_steps: int = 5
    remediation_max_llm_calls: int = 4
    remediation_max_plan_revisions: int = 2
    remediation_approval_ttl_seconds: int = 900
    remediation_execution_timeout_seconds: int = 120
    remediation_max_concurrent_executions: int = 1

    # Verification & Long-term Memory (Phase 7)
    verification_min_observation_seconds: int = 30
    verification_max_observation_seconds: int = 180
    verification_poll_interval_seconds: int = 5
    verification_min_request_samples: int = 100
    verification_required_stable_windows: int = 2
    verification_max_llm_calls: int = 4
    verification_max_follow_up_tasks: int = 4
    verification_max_rounds: int = 3
    verification_max_concurrent_runs: int = 2
    require_human_incident_closure: bool = True

    memory_enabled: bool = True
    memory_embeddings_enabled: bool = False
    memory_embedding_provider: str = ""
    memory_embedding_model: str = ""
    memory_embedding_dimensions: int = 0
    memory_retrieval_top_k: int = 5
    memory_max_context_tokens: int = 3000
    memory_max_records_per_source: int = 2
    memory_max_retrieval_calls: int = 2
    memory_max_extraction_llm_calls: int = 2

    # Git & deployment fixtures
    git_fixture_path: str = "/fixtures/demo-repo"
    deployments_fixture_path: str = "/fixtures/deployments/deployments.json"

    # Sandbox control plane & tool providers
    sandbox_executor_url: str = "http://sandbox-executor:8002"
    enable_sandbox_lab: bool = True
    prometheus_url: str = "http://prometheus:9090"
    orders_api_sandbox_url: str = "http://orders-api-sandbox:8001"
    inventory_service_sandbox_url: str = "http://inventory-service-sandbox:8003"
    tool_max_concurrency: int = 8
    tool_default_timeout_seconds: float = 10.0
    tool_max_output_bytes: int = 32768

    # Observability
    otel_service_name: str = "opspilot-api"
    otel_exporter_otlp_endpoint: str = ""
    langfuse_enabled: bool = False

    # Phase 11: External Agent Runtimes (Antigravity / Codex)
    ai_runtime: str = "deterministic_test"
    external_agent_runtime_enabled: bool = True
    codex_runtime_enabled: bool = False
    external_max_concurrent_tasks: int = 1
    external_max_tasks_per_investigation: int = 12
    external_max_task_duration_seconds: int = 180
    external_max_follow_up_rounds: int = 2
    external_max_retries: int = 1

    # Phase 12: Multi-Agent Optimization
    optimization_policy_mode: Literal["baseline", "optimized", "experimental"] = "baseline"
    optimization_policy_version: str = "opt-v1"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_production_safety(self) -> None:
        """Fail closed when staging/production runs with insecure defaults or unsafe flags."""
        if self.app_env not in ("staging", "production"):
            return
        errors: list[str] = []
        if "CHANGE_ME" in self.jwt_secret_key or len(self.jwt_secret_key) < 32:
            errors.append("JWT_SECRET_KEY must be >= 32 chars and not a placeholder")
        if "CHANGE_ME" in self.webhook_signing_secret:
            errors.append("WEBHOOK_SIGNING_SECRET must not use placeholder default")
        if "CHANGE_ME" in self.internal_sandbox_token:
            errors.append("INTERNAL_SANDBOX_TOKEN must not use placeholder default")
        if "CHANGE_ME" in self.database_url:
            errors.append("DATABASE_URL must not use placeholder credentials")
        if self.allow_self_approval:
            errors.append("ALLOW_SELF_APPROVAL must be false")
        if not self.require_approval_for_mutations:
            errors.append("REQUIRE_APPROVAL_FOR_MUTATIONS must be true")
        if self.allow_production_mutations:
            errors.append("ALLOW_PRODUCTION_MUTATIONS must be false")
        if "*" in self.cors_origin_list:
            errors.append("CORS_ORIGINS must not contain wildcard '*'")
        if self.app_env == "production" and (
            self.dev_seed_investigator_password or self.dev_seed_approver_password
        ):
            errors.append("Development seed passwords must be empty in production")
        if errors:
            raise ValueError("Unsafe production configuration: " + "; ".join(errors))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
