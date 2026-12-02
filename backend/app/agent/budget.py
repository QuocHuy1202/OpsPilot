"""Concurrency-safe global and per-agent execution budget manager."""

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.config import Settings, get_settings


@dataclass
class BudgetReservation:
    """Reserved resource slice for a single specialist or supervisor step."""

    tool_calls: int
    llm_calls: int


@dataclass
class BudgetManager:
    """Thread/async-safe budget tracker shared across all agents in an investigation."""

    max_supervisor_rounds: int
    max_tasks: int
    max_parallel_workers: int
    max_tool_calls: int
    max_llm_calls: int
    max_total_tokens: int
    max_duration_seconds: int
    max_estimated_cost_usd: float
    max_rca_rounds: int = 3
    max_rca_hypotheses: int = 6
    max_rca_follow_up_tasks: int = 4
    max_rca_llm_calls: int = 6
    max_rca_context_tokens: int = 12000
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    deadline: datetime = field(init=False)

    supervisor_rounds: int = 0
    delegated_tasks: int = 0
    active_workers: int = 0
    tool_calls_used: int = 0
    llm_calls_used: int = 0
    reserved_tool_calls: int = 0
    reserved_llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    unknown_cost_reported: bool = False
    rca_rounds: int = 0
    rca_follow_up_tasks_used: int = 0
    rca_llm_calls_used: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def __post_init__(self) -> None:
        self.deadline = self.started_at + timedelta(seconds=self.max_duration_seconds)

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "BudgetManager":
        """Construct BudgetManager from application settings."""
        cfg = settings or get_settings()
        return cls(
            max_supervisor_rounds=cfg.agent_max_supervisor_rounds,
            max_tasks=cfg.agent_max_tasks,
            max_parallel_workers=cfg.agent_max_parallel_workers,
            max_tool_calls=cfg.agent_max_tool_calls,
            max_llm_calls=cfg.agent_max_llm_calls,
            max_total_tokens=cfg.agent_max_total_tokens,
            max_duration_seconds=cfg.agent_max_duration_seconds,
            max_estimated_cost_usd=cfg.agent_max_estimated_cost_usd,
            max_rca_rounds=cfg.rca_max_rounds,
            max_rca_hypotheses=cfg.rca_max_hypotheses,
            max_rca_follow_up_tasks=cfg.rca_max_follow_up_tasks,
            max_rca_llm_calls=cfg.rca_max_llm_calls,
            max_rca_context_tokens=cfg.rca_max_context_tokens,
        )

    def is_expired(self) -> bool:
        """Return True if wall-clock deadline has passed."""
        return datetime.now(UTC) >= self.deadline

    def is_exhausted(self) -> bool:
        """Return True if any global hard limit has been reached."""
        total_tokens = self.input_tokens + self.output_tokens
        return (
            self.is_expired()
            or self.tool_calls_used >= self.max_tool_calls
            or self.llm_calls_used >= self.max_llm_calls
            or total_tokens >= self.max_total_tokens
            or self.estimated_cost_usd >= self.max_estimated_cost_usd
        )

    async def reserve_llm_call(self) -> bool:
        """Atomically reserve one LLM call if budget remains."""
        async with self._lock:
            if self.is_exhausted():
                return False
            if self.llm_calls_used + self.reserved_llm_calls >= self.max_llm_calls:
                return False
            self.reserved_llm_calls += 1
            return True

    async def reconcile_llm_call(
        self,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        cost_known: bool = True,
    ) -> None:
        """Reconcile actual LLM usage after completion."""
        async with self._lock:
            if self.reserved_llm_calls > 0:
                self.reserved_llm_calls -= 1
            self.llm_calls_used += 1
            self.input_tokens += max(0, input_tokens)
            self.output_tokens += max(0, output_tokens)
            if cost_known and cost_usd > 0:
                self.estimated_cost_usd += cost_usd
            elif not cost_known:
                self.unknown_cost_reported = True

    async def reserve_worker(self, *, tool_calls: int, llm_calls: int) -> BudgetReservation | None:
        """Reserve bounded tool/LLM capacity before dispatching a parallel worker."""
        async with self._lock:
            if self.is_exhausted():
                return None
            if self.delegated_tasks >= self.max_tasks:
                return None
            if self.active_workers >= self.max_parallel_workers:
                return None

            avail_tools = max(
                0, self.max_tool_calls - self.tool_calls_used - self.reserved_tool_calls
            )
            avail_llms = max(0, self.max_llm_calls - self.llm_calls_used - self.reserved_llm_calls)
            grant_tools = min(tool_calls, avail_tools)
            grant_llms = min(llm_calls, avail_llms)
            if grant_llms <= 0:
                return None

            self.reserved_tool_calls += grant_tools
            self.reserved_llm_calls += grant_llms
            self.delegated_tasks += 1
            self.active_workers += 1
            return BudgetReservation(tool_calls=grant_tools, llm_calls=grant_llms)

    async def release_worker(
        self,
        reservation: BudgetReservation,
        *,
        actual_tool_calls: int,
        actual_llm_calls: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
    ) -> None:
        """Release worker reservation and reconcile actual resource consumption."""
        async with self._lock:
            self.reserved_tool_calls = max(0, self.reserved_tool_calls - reservation.tool_calls)
            self.reserved_llm_calls = max(0, self.reserved_llm_calls - reservation.llm_calls)
            self.tool_calls_used += max(0, actual_tool_calls)
            self.llm_calls_used += max(0, actual_llm_calls)
            self.input_tokens += max(0, input_tokens)
            self.output_tokens += max(0, output_tokens)
            self.estimated_cost_usd += max(0.0, cost_usd)
            self.active_workers = max(0, self.active_workers - 1)

    def snapshot(self) -> dict[str, Any]:
        """Return serializable budget status for state & APIs."""
        total_tokens = self.input_tokens + self.output_tokens
        return {
            "supervisor_rounds": self.supervisor_rounds,
            "max_supervisor_rounds": self.max_supervisor_rounds,
            "delegated_tasks": self.delegated_tasks,
            "max_tasks": self.max_tasks,
            "tool_calls_used": self.tool_calls_used,
            "max_tool_calls": self.max_tool_calls,
            "llm_calls_used": self.llm_calls_used,
            "max_llm_calls": self.max_llm_calls,
            "total_tokens": total_tokens,
            "max_total_tokens": self.max_total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "max_estimated_cost_usd": self.max_estimated_cost_usd,
            "unknown_cost_reported": self.unknown_cost_reported,
            "rca_rounds": self.rca_rounds,
            "max_rca_rounds": self.max_rca_rounds,
            "rca_follow_up_tasks_used": self.rca_follow_up_tasks_used,
            "max_rca_follow_up_tasks": self.max_rca_follow_up_tasks,
            "rca_llm_calls_used": self.rca_llm_calls_used,
            "max_rca_llm_calls": self.max_rca_llm_calls,
            "deadline_utc": self.deadline.isoformat(),
            "exhausted": self.is_exhausted(),
        }
