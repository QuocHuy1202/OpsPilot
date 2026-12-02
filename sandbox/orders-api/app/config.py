"""Configuration for the isolated Orders API sandbox."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class SandboxOrdersSettings(BaseSettings):
    """Typed settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sandbox_database_url: str = Field(
        default="postgresql+asyncpg://sandbox:CHANGE_ME@sandbox-postgres:5432/orders_sandbox",
        repr=False,
    )

    @field_validator("sandbox_database_url")
    @classmethod
    def normalize_async_driver(cls, value: str) -> str:
        """Ensure asyncpg driver is used for async SQLAlchemy engine."""
        return value.replace("postgresql+psycopg://", "postgresql+asyncpg://")
    internal_sandbox_token: str = Field(default="CHANGE_ME_SANDBOX_TOKEN", repr=False)
    inventory_service_url: str = "http://inventory-service-sandbox:8003"
    inventory_timeout_seconds: float = 1.5

    db_pool_size: int = 5
    db_max_overflow: int = 2
    db_pool_timeout_seconds: float = 1.5

    otel_service_name: str = "orders-api-sandbox"
    otel_exporter_otlp_endpoint: str = ""
    log_level: str = "INFO"
    log_buffer_max_entries: int = 1000


@lru_cache(maxsize=1)
def get_orders_settings() -> SandboxOrdersSettings:
    """Return cached sandbox settings."""
    return SandboxOrdersSettings()
