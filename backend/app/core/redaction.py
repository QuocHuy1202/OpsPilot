"""Redaction utilities for logs, traces, and tool payloads."""

import re
from typing import Any

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "secret",
        "api_key",
        "llm_api_key",
        "token",
        "access_token",
        "authorization",
        "jwt_secret_key",
        "webhook_signing_secret",
        "internal_sandbox_token",
    }
)

_TOKEN_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{10,}\b"),
    re.compile(r"(://[^:\s]+:)([^@\s]+)(@)"),
]


def redact_text(value: str) -> str:
    """Redact common credential patterns from free-form text."""
    result = value
    result = _TOKEN_PATTERNS[0].sub(r"\1[REDACTED]", result)
    result = _TOKEN_PATTERNS[1].sub("[REDACTED_API_KEY]", result)
    result = _TOKEN_PATTERNS[2].sub(r"\1[REDACTED]\3", result)
    return result


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and credential patterns in dictionaries."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = redact_dict(value)
        elif isinstance(value, list):
            sanitized[key] = [
                redact_dict(item)
                if isinstance(item, dict)
                else (redact_text(item) if isinstance(item, str) else item)
                for item in value
            ]
        elif isinstance(value, str):
            sanitized[key] = redact_text(value)
        else:
            sanitized[key] = value
    return sanitized
