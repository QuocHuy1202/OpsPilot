"""Isolated Sandbox Executor service (no shell, no Docker socket, allowlist only)."""

import hmac
import os
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(title="OpsPilot Sandbox Executor", version="0.1.0")

ALLOWED_ACTIONS = frozenset(
    {"restart_sandbox_service", "apply_sandbox_migration", "run_verification"}
)


class SandboxExecuteRequest(BaseModel):
    """Typed allowlisted execution request."""

    action: Literal["restart_sandbox_service", "apply_sandbox_migration", "run_verification"]
    target_id: str = Field(min_length=1, max_length=128)
    plan_hash: str = Field(min_length=16, max_length=128)
    idempotency_key: str = Field(min_length=8, max_length=128)
    approval_id: str = Field(min_length=1, max_length=128)


def _verify_internal_token(x_sandbox_token: str | None) -> None:
    expected = os.getenv("INTERNAL_SANDBOX_TOKEN", "")
    if not expected or not x_sandbox_token or not hmac.compare_digest(x_sandbox_token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing internal sandbox token",
        )


@app.get("/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "service": "sandbox-executor", "mode": "isolated"}


@app.post("/execute")
def execute_action(
    payload: SandboxExecuteRequest,
    x_sandbox_token: str | None = Header(default=None),
) -> dict[str, str]:
    """Validate internal auth and allowlist; mutation handlers are wired in later phases."""
    _verify_internal_token(x_sandbox_token)
    if payload.action not in ALLOWED_ACTIONS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Action not in allowlist",
        )
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Sandbox execution handlers are scheduled for later remediation phase",
    )
