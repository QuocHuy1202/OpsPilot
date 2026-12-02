"""Security guards for external project directory access, symlink containment, and secret redaction."""

import os
import re
from pathlib import Path

EXCLUDED_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        "bin",
        "obj",
        "dist",
        "build",
        ".next",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "target",
        ".ssh",
    }
)

EXCLUDED_FILE_PATTERNS = (
    ".env",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.",
)

_SECRET_PATTERNS = (
    (
        re.compile(
            r"(?i)(api[_-]?key|secret|password|passwd|token|bearer)\s*[:=]\s*['\"]?([^\s'\"]{6,})"
        ),
        r"\1=***REDACTED***",
    ),
    (
        re.compile(r"(?i)(postgres(?:ql)?|mysql|mongodb|redis)://[^\s'\"]+"),
        r"\1://***REDACTED***",
    ),
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
        "***REDACTED_PRIVATE_KEY***",
    ),
)


def is_excluded_name(name: str) -> bool:
    """Return True if a file or directory name is excluded by default."""
    lower = name.lower()
    if lower in EXCLUDED_DIRS:
        return True
    return any(
        lower == pat or lower.endswith(pat) or pat in lower for pat in EXCLUDED_FILE_PATTERNS
    )


def validate_authorized_path(root_dir: Path, relative_path: str) -> Path:
    """Resolve relative_path safely inside root_dir; reject traversal, symlinks, and sensitive files."""
    if not relative_path or relative_path.startswith(("/", "\\")) or ":" in relative_path:
        raise ValueError("Path must be relative to the registered project root")
    if ".." in Path(relative_path).parts:
        raise ValueError("Path traversal ('..') is forbidden")

    root_real = Path(os.path.realpath(root_dir))
    candidate = root_real / relative_path
    if candidate.is_symlink():
        raise ValueError("Symlink traversal is forbidden")
    candidate_real = Path(os.path.realpath(candidate))
    try:
        candidate_real.relative_to(root_real)
    except ValueError as exc:
        raise ValueError("Resolved path escapes registered project root") from exc

    for part in candidate_real.relative_to(root_real).parts:
        if is_excluded_name(part):
            raise ValueError(f"Access to excluded or sensitive path '{part}' is forbidden")

    return candidate_real


def redact_sensitive_content(text: str) -> str:
    """Redact credentials, connection strings, and private keys from code excerpts."""
    redacted = text
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted
