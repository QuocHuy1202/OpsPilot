"""Controlled in-process fault state for INC-002, INC-003, and INC-005."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import get_sandbox_engine


@dataclass
class FaultState:
    """Bounded in-process fault flags (never exposed with ground-truth labels)."""

    code_regression_enabled: bool = False
    cpu_regression_enabled: bool = False
    cpu_iterations: int = 2_500_000
    pool_exhaustion_enabled: bool = False
    held_connections_target: int = 6
    _held_conns: list[AsyncConnection] = field(default_factory=list)
    _expiry_task: asyncio.Task[None] | None = None

    async def apply(
        self,
        *,
        code_regression_enabled: bool | None = None,
        cpu_regression_enabled: bool | None = None,
        cpu_iterations: int | None = None,
        pool_exhaustion_enabled: bool | None = None,
        held_connections_target: int | None = None,
        ttl_seconds: int = 120,
    ) -> dict[str, Any]:
        """Update fault state and enforce bounded TTL cleanup."""
        if code_regression_enabled is not None:
            self.code_regression_enabled = code_regression_enabled
        if cpu_regression_enabled is not None:
            self.cpu_regression_enabled = cpu_regression_enabled
        if cpu_iterations is not None:
            self.cpu_iterations = max(10_000, min(cpu_iterations, 10_000_000))
        if held_connections_target is not None:
            self.held_connections_target = max(1, min(held_connections_target, 10))
        if pool_exhaustion_enabled is not None:
            self.pool_exhaustion_enabled = pool_exhaustion_enabled
            if pool_exhaustion_enabled:
                await self._acquire_held_connections()
            else:
                await self._release_held_connections()

        if self._expiry_task and not self._expiry_task.done():
            self._expiry_task.cancel()
        if any(
            [
                self.code_regression_enabled,
                self.cpu_regression_enabled,
                self.pool_exhaustion_enabled,
            ]
        ):
            self._expiry_task = asyncio.create_task(self._auto_reset_after(ttl_seconds))

        return self.snapshot()

    async def reset_all(self) -> dict[str, Any]:
        """Release all held connections and disable all fault flags."""
        if self._expiry_task and not self._expiry_task.done():
            self._expiry_task.cancel()
        self.code_regression_enabled = False
        self.cpu_regression_enabled = False
        self.pool_exhaustion_enabled = False
        await self._release_held_connections()
        return self.snapshot()

    async def _acquire_held_connections(self) -> None:
        await self._release_held_connections()
        engine = get_sandbox_engine()
        for _ in range(self.held_connections_target):
            try:
                conn = await asyncio.wait_for(engine.connect(), timeout=1.5)
                self._held_conns.append(conn)
            except Exception:
                break

    async def _release_held_connections(self) -> None:
        for conn in self._held_conns:
            try:
                await conn.close()
            except Exception:
                pass
        self._held_conns.clear()

    async def _auto_reset_after(self, ttl_seconds: int) -> None:
        try:
            await asyncio.sleep(max(10, min(ttl_seconds, 300)))
            await self.reset_all()
        except asyncio.CancelledError:
            return

    def snapshot(self) -> dict[str, Any]:
        """Return current fault state without exposing ground-truth labels."""
        return {
            "code_regression_enabled": self.code_regression_enabled,
            "cpu_regression_enabled": self.cpu_regression_enabled,
            "cpu_iterations": self.cpu_iterations,
            "pool_exhaustion_enabled": self.pool_exhaustion_enabled,
            "held_connections": len(self._held_conns),
        }


FAULT_STATE = FaultState()
