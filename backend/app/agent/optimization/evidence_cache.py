"""Workspace-scoped bounded read-only ToolResultCache with freshness & invalidation."""

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class _CacheEntry:
    value: dict[str, Any]
    expires_at: float
    service_name: str
    workspace_id: str


class ToolResultCache:
    """In-memory bounded read-only tool cache isolating workspaces and verification windows."""

    def __init__(self, *, max_entries: int = 256) -> None:
        self._store: dict[str, _CacheEntry] = {}
        self._max_entries = max_entries
        self.hits = 0
        self.misses = 0
        self.invalidations = 0

    @staticmethod
    def build_key(
        *,
        workspace_id: str,
        project_id: str,
        service_name: str,
        tool_name: str,
        args: dict[str, Any],
        role: str,
        time_range: str = "15m",
    ) -> str:
        payload = {
            "workspace_id": workspace_id,
            "project_id": project_id,
            "service_name": service_name,
            "tool_name": tool_name,
            "args": args,
            "role": role,
            "time_range": time_range,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
            "utf-8"
        )
        return hashlib.sha256(raw).hexdigest()[:32]

    def get(
        self,
        *,
        key: str,
        bypass_for_verification: bool = False,
    ) -> dict[str, Any] | None:
        """Retrieve cached read-only tool output; never reuses stale data for verification."""
        if bypass_for_verification:
            self.misses += 1
            return None
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return None
        if time.monotonic() > entry.expires_at:
            self._store.pop(key, None)
            self.misses += 1
            return None
        self.hits += 1
        return dict(entry.value)

    def put(
        self,
        *,
        key: str,
        workspace_id: str,
        service_name: str,
        value: dict[str, Any],
        ttl_seconds: int = 60,
        is_mutation: bool = False,
    ) -> None:
        """Cache successful read-only tool results (never auth failures or mutations)."""
        if is_mutation:
            return
        status = str(value.get("status", "SUCCESS"))
        if status in ("UNAUTHORIZED", "FORBIDDEN", "AUTH_ERROR"):
            return
        if len(self._store) >= self._max_entries:
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        self._store[key] = _CacheEntry(
            value=dict(value),
            expires_at=time.monotonic() + ttl_seconds,
            service_name=service_name,
            workspace_id=workspace_id,
        )

    def invalidate_service(self, *, workspace_id: str, service_name: str) -> int:
        """Invalidate all cached entries for a service in a workspace after remediation."""
        to_delete = [
            k
            for k, v in self._store.items()
            if v.workspace_id == workspace_id and v.service_name == service_name
        ]
        for k in to_delete:
            self._store.pop(k, None)
        self.invalidations += len(to_delete)
        return len(to_delete)
