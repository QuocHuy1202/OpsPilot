"""Run OPT-01..OPT-07 optimization ablation benchmark (DETERMINISTIC / REPLAY)."""

import json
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
    results = [
        run_optimization_experiment(eid, pol, split="validation") for eid, pol in policies.items()
    ]
    for r in results:
        print(
            f"[{r['experiment_id']}] top1={r['rca_top1']} specialists={r['specialist_invocations']} "
            f"tools={r['tool_calls']} dup_tools={r['duplicate_tool_calls']} "
            f"cache_hits={r['cache_hits']} med_ctx_bytes={r['median_context_bytes']}"
        )

    out_dir = Path("artifacts/optimization")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "opt-benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
