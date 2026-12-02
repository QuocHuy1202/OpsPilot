"""Reproducible E01-E06 experiment configurations and evaluation budget controls."""

from evaluation.schemas.contracts import EvaluationConfiguration, ExecutionMode
from pydantic import BaseModel


class EvaluationBudgetPolicy(BaseModel):
    """Explicit benchmark-level cost and runtime limits."""

    max_cases: int = 100
    max_concurrent_runs: int = 1
    max_runtime_seconds: int = 600
    max_llm_calls: int = 1000
    max_total_tokens: int = 500000
    max_estimated_cost_usd: float = 0.0
    confirm_paid_execution: bool = False


def get_experiment_configurations(
    execution_mode: ExecutionMode = "DETERMINISTIC_TEST",
    model_provider: str = "deterministic_test",
    model_identifier: str = "deterministic-test-v1",
) -> dict[str, EvaluationConfiguration]:
    """Return the controlled E01-E06 experiment matrix."""
    specs = [
        ("E01", "Single-Agent Baseline", "single_agent", False, False, False),
        (
            "E02",
            "Multi-Agent Sequential (No Memory, No Critic)",
            "multi_agent",
            False,
            False,
            False,
        ),
        ("E03", "Multi-Agent Parallel (No Memory, No Critic)", "multi_agent", False, False, True),
        ("E04", "Multi-Agent Parallel + Critic (No Memory)", "multi_agent", False, True, True),
        ("E05", "Multi-Agent Parallel + Memory (No Critic)", "multi_agent", True, False, True),
        ("E06", "Full Multi-Agent Parallel + Memory + Critic", "multi_agent", True, True, True),
    ]
    out: dict[str, EvaluationConfiguration] = {}
    for cid, name, arch, mem, critic, parallel in specs:
        out[cid] = EvaluationConfiguration(
            config_id=cid,
            name=name,
            architecture_mode=arch,
            memory_enabled=mem,
            critic_enabled=critic,
            parallel_execution=parallel,
            execution_mode=execution_mode,
            model_provider=model_provider,
            model_identifier=model_identifier,
        )
    return out
