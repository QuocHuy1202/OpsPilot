"""Compare OPT-01 baseline vs OPT-07 full optimized metrics."""

import json
import sys
from pathlib import Path


def main() -> int:
    path = Path("artifacts/optimization/opt-benchmark.json")
    if not path.exists():
        print("Run scripts/benchmark-optimization.py first.")
        return 1
    rows = {r["experiment_id"]: r for r in json.loads(path.read_text(encoding="utf-8"))}
    b, o = rows["OPT-01"], rows["OPT-07"]
    spec_red = round(
        (1 - o["specialist_invocations"] / max(b["specialist_invocations"], 1)) * 100, 2
    )
    tool_red = round((1 - o["tool_calls"] / max(b["tool_calls"], 1)) * 100, 2)
    ctx_red = round((1 - o["median_context_bytes"] / max(b["median_context_bytes"], 1)) * 100, 2)
    print(
        {
            "baseline_top1": b["rca_top1"],
            "optimized_top1": o["rca_top1"],
            "specialist_reduction_pct": spec_red,
            "tool_call_reduction_pct": tool_red,
            "median_context_reduction_pct": ctx_red,
        }
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
