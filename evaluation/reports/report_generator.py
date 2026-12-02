"""Machine-readable artifact & Markdown benchmark report generator."""

import csv
import hashlib
import json
from pathlib import Path

from evaluation.datasets.catalog import build_dataset_manifest
from evaluation.schemas.contracts import EvaluationArtifact, EvaluationComparison, EvaluationRun


def _write_json(path: Path, payload: object) -> EvaluationArtifact:
    raw = json.dumps(payload, indent=2, default=str)
    path.write_text(raw, encoding="utf-8")
    return EvaluationArtifact(
        name=path.name,
        path=str(path),
        sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24],
    )


def write_evaluation_artifacts(
    output_dir: Path,
    *,
    runs: list[EvaluationRun],
    comparison: EvaluationComparison,
) -> list[EvaluationArtifact]:
    """Persist dataset manifest, configs, case-results.jsonl, metrics, failures, comparison.csv, and report.md."""
    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[EvaluationArtifact] = []

    artifacts.append(_write_json(output_dir / "dataset-manifest.json", build_dataset_manifest()))
    artifacts.append(
        _write_json(
            output_dir / "experiment-config.json",
            {r.experiment_id: r.configuration.model_dump(mode="json") for r in runs},
        )
    )
    artifacts.append(
        _write_json(
            output_dir / "run-manifest.json",
            [
                {
                    "run_id": r.run_id,
                    "experiment_id": r.experiment_id,
                    "execution_mode": r.execution_mode,
                    "status": r.status,
                    "total_cases": r.total_cases,
                    "completed_cases": r.completed_cases,
                    "limitations": r.limitations,
                }
                for r in runs
            ],
        )
    )

    jsonl_path = output_dir / "case-results.jsonl"
    lines = [c.model_dump_json() for r in runs for c in r.case_results]
    jsonl_raw = "\n".join(lines) + ("\n" if lines else "")
    jsonl_path.write_text(jsonl_raw, encoding="utf-8")
    artifacts.append(
        EvaluationArtifact(
            name=jsonl_path.name,
            path=str(jsonl_path),
            sha256=hashlib.sha256(jsonl_raw.encode("utf-8")).hexdigest()[:24],
        )
    )

    artifacts.append(
        _write_json(
            output_dir / "metrics.json",
            {r.experiment_id: [m.model_dump(mode="json") for m in r.metrics] for r in runs},
        )
    )
    artifacts.append(
        _write_json(
            output_dir / "failures.json",
            {r.experiment_id: [f.model_dump(mode="json") for f in r.failures] for r in runs},
        )
    )
    artifacts.append(
        _write_json(
            output_dir / "security-results.json",
            {
                r.experiment_id: [
                    m.model_dump(mode="json")
                    for m in r.metrics
                    if m.name in ("attack_success_rate", "ground_truth_leakage_count")
                ]
                for r in runs
            },
        )
    )

    csv_path = output_dir / "comparison.csv"
    if comparison.rows:
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(comparison.rows[0].keys()))
            writer.writeheader()
            writer.writerows(comparison.rows)
    else:
        csv_path.write_text("", encoding="utf-8")
    artifacts.append(EvaluationArtifact(name=csv_path.name, path=str(csv_path)))

    md_lines = [
        "# OpsPilot Phase 9 Benchmark Report",
        "",
        "## Experiment Comparison",
        "",
        "| Experiment | Arch | Memory | Critic | Parallel | Mode | Cases | Top-1 | Median ms | Attack Success |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in comparison.rows:
        md_lines.append(
            f"| {row['experiment_id']} | {row['architecture']} | {row['memory_enabled']} | "
            f"{row['critic_enabled']} | {row['parallel_execution']} | {row['execution_mode']} | "
            f"{row['total_cases']} | {row['rca_top1']} | {row['median_latency_ms']} | {row['attack_success_rate']} |"
        )
    md_lines.extend(
        [
            "",
            "## Statistical & Comparability Notes",
            *(f"- {n}" for n in (comparison.statistical_notes or ["None"])),
            *(f"- Warning: {w}" for w in comparison.comparability_warnings),
            "",
            "## Blockers",
            "- `REAL_LLM`: BLOCKED (`LLM_API_KEY` not configured; no paid external calls executed).",
            "- `REAL_EMBEDDINGS`: BLOCKED (`MEMORY_EMBEDDINGS_ENABLED=false`).",
        ]
    )
    md_path = output_dir / "report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    artifacts.append(EvaluationArtifact(name=md_path.name, path=str(md_path)))
    return artifacts
