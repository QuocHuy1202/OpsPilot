"""Validate Phase 12.1 adaptive reasoning accuracy recovery and efficiency gates."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.optimization_benchmark import (  # noqa: E402
    get_opt_policies,
    run_optimization_experiment,
)


def main() -> int:
    policies = get_opt_policies()
    baseline = run_optimization_experiment("OPT-01", policies["OPT-01"], split="validation")
    opt07 = run_optimization_experiment("OPT-07", policies["OPT-07"], split="validation")
    opt11 = run_optimization_experiment("OPT-11", policies["OPT-11"], split="validation")

    spec_reduction = (
        baseline["specialist_invocations"] - opt11["specialist_invocations"]
    ) / baseline["specialist_invocations"]
    tool_reduction = (baseline["tool_calls"] - opt11["tool_calls"]) / baseline["tool_calls"]
    ctx_reduction = (baseline["median_context_bytes"] - opt11["median_context_bytes"]) / baseline[
        "median_context_bytes"
    ]

    print(
        f"OPT-01 top1={baseline['rca_top1']} | "
        f"OPT-07 top1={opt07['rca_top1']} | "
        f"OPT-11 top1={opt11['rca_top1']}"
    )
    print(
        f"OPT-11 reductions vs OPT-01: specialists={spec_reduction:.1%}, "
        f"tools={tool_reduction:.1%}, context={ctx_reduction:.1%}"
    )

    assert opt11["rca_top1"] >= 0.95, f"OPT-11 top1 regression: {opt11['rca_top1']}"
    assert spec_reduction >= 0.30, f"Specialist reduction below 30%: {spec_reduction:.1%}"
    assert tool_reduction >= 0.30, f"Tool reduction below 30%: {tool_reduction:.1%}"
    assert ctx_reduction >= 0.20, f"Context reduction below 20%: {ctx_reduction:.1%}"
    print("Phase 12.1 adaptive reasoning validation gates PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
