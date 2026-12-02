"""Authorized Evaluator/Admin-only Phase 9 Evaluation & Benchmark REST endpoints."""

import csv
import json
import os
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import require_workspace_role
from app.core.exceptions import NotFoundError
from app.db.models import WorkspaceMember

router = APIRouter(prefix="/workspaces/{workspace_id}/evaluations", tags=["evaluations"])


def _artifacts_dir() -> Path:
    configured = os.getenv("EVALUATION_ARTIFACTS_DIR", "").strip()
    if configured:
        return Path(configured)
    for candidate in (Path("artifacts/evaluation"), Path("../artifacts/evaluation")):
        if candidate.exists():
            return candidate
    return Path("artifacts/evaluation")


def _read_json_safe(name: str, default: Any) -> Any:
    path = _artifacts_dir() / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


@router.get("/datasets", response_model=dict[str, Any])
async def get_evaluation_datasets(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> dict[str, Any]:
    """Return versioned evaluation dataset manifest (no ground-truth answers)."""
    manifest = _read_json_safe("dataset-manifest.json", None)
    if manifest is None:
        return {
            "workspace_id": str(workspace_id),
            "status": "NOT_RUN",
            "metadata": None,
            "families": {},
        }
    return {
        "workspace_id": str(workspace_id),
        "status": "AVAILABLE",
        **manifest,
    }


@router.get("/experiments", response_model=dict[str, Any])
async def get_evaluation_experiments(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> dict[str, Any]:
    """Return versioned experiment configurations (E01-E06)."""
    configs = _read_json_safe("experiment-config.json", {})
    return {
        "workspace_id": str(workspace_id),
        "experiments": configs,
    }


@router.get("/runs", response_model=list[dict[str, Any]])
async def list_evaluation_runs(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> list[dict[str, Any]]:
    """List benchmark runs persisted in evaluation artifacts."""
    runs = _read_json_safe("run-manifest.json", [])
    return list(runs) if isinstance(runs, list) else []


@router.get("/runs/{run_id}", response_model=dict[str, Any])
async def get_evaluation_run(
    workspace_id: UUID,
    run_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> dict[str, Any]:
    """Return a single benchmark run manifest."""
    runs = _read_json_safe("run-manifest.json", [])
    for r in runs:
        if r.get("run_id") == run_id:
            return dict(r)
    raise NotFoundError(f"Evaluation run '{run_id}' not found")


@router.get("/runs/{run_id}/metrics", response_model=list[dict[str, Any]])
async def get_evaluation_run_metrics(
    workspace_id: UUID,
    run_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> list[dict[str, Any]]:
    """Return computed deterministic metrics for an experiment or run ID."""
    runs = _read_json_safe("run-manifest.json", [])
    exp_id = run_id
    for r in runs:
        if r.get("run_id") == run_id:
            exp_id = str(r.get("experiment_id", run_id))
            break
    metrics_map = _read_json_safe("metrics.json", {})
    if exp_id not in metrics_map:
        raise NotFoundError(f"Metrics for run '{run_id}' not found")
    return list(metrics_map[exp_id])


@router.get("/runs/{run_id}/cases", response_model=list[dict[str, Any]])
async def get_evaluation_run_cases(
    workspace_id: UUID,
    run_id: str,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> list[dict[str, Any]]:
    """Return case-level evaluation results for an experiment or run ID."""
    runs = _read_json_safe("run-manifest.json", [])
    exp_id = run_id
    for r in runs:
        if r.get("run_id") == run_id:
            exp_id = str(r.get("experiment_id", run_id))
            break
    jsonl_path = _artifacts_dir() / "case-results.jsonl"
    if not jsonl_path.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("experiment_id") == exp_id:
            items.append(row)
    return items


@router.get("/comparisons", response_model=dict[str, Any])
async def get_evaluation_comparisons(
    workspace_id: UUID,
    _member: Annotated[
        WorkspaceMember,
        Depends(require_workspace_role("approver", "admin")),
    ],
) -> dict[str, Any]:
    """Return side-by-side experiment comparison rows."""
    csv_path = _artifacts_dir() / "comparison.csv"
    rows: list[dict[str, Any]] = []
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    return {
        "workspace_id": str(workspace_id),
        "rows": rows,
        "real_llm_status": "BLOCKED",
        "real_embeddings_status": "BLOCKED",
    }
