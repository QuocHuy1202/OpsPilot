#!/usr/bin/env python3
"""Initialize a reproducible local read-only Git fixture repo and deployment manifests."""

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIT_FIXTURE_DIR = ROOT / "fixtures" / "git-repo"
DEPLOYMENTS_FILE = ROOT / "fixtures" / "deployments" / "deployments.json"


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        env=merged_env,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def init_git_fixture(target_dir: Path = GIT_FIXTURE_DIR, deployments_path: Path = DEPLOYMENTS_FILE) -> list[dict[str, str]]:
    """Build real Git commit history and corresponding deployment event fixtures."""
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    deployments_path.parent.mkdir(parents=True, exist_ok=True)

    _git(target_dir, "init", "-b", "main")
    _git(target_dir, "config", "user.name", "OpsPilot Fixture Bot")
    _git(target_dir, "config", "user.email", "fixture-bot@opspilot.local")

    commits_meta: list[dict[str, str]] = []

    def commit_step(
        filename: str,
        content: str,
        message: str,
        commit_date: str,
        version: str,
        deployed_at: str,
    ) -> None:
        file_path = target_dir / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        _git(target_dir, "add", filename)
        env = {
            "GIT_AUTHOR_DATE": commit_date,
            "GIT_COMMITTER_DATE": commit_date,
        }
        _git(target_dir, "commit", "-m", message, env=env)
        sha = _git(target_dir, "rev-parse", "HEAD")
        commits_meta.append(
            {
                "commit_sha": sha,
                "message": message,
                "version": version,
                "deployed_at": deployed_at,
            }
        )

    commit_step(
        "orders_api/service.py",
        '"""Initial orders-api implementation."""\n\n\ndef list_orders() -> list[dict]:\n    return []\n',
        "feat(orders-api): initial orders service implementation",
        "2026-11-20T09:00:00Z",
        "v0.1.0",
        "2026-11-20T10:15:00Z",
    )
    commit_step(
        "orders_api/migrations/0001_indexes.sql",
        "CREATE INDEX ix_orders_customer_id_created_at ON orders (customer_id, created_at);\n",
        "perf(orders-api): add composite index for healthy baseline customer queries",
        "2026-11-22T14:00:00Z",
        "v0.1.1",
        "2026-11-22T15:30:00Z",
    )
    commit_step(
        "orders_api/queries.py",
        'def get_customer_orders_sql() -> str:\n    return "SELECT id, status, total_amount, created_at FROM orders WHERE customer_id = :cid ORDER BY created_at DESC LIMIT 50"\n',
        "feat(orders-api): add paginated customer order lookup query",
        "2026-11-25T11:00:00Z",
        "v0.2.0",
        "2026-11-25T12:00:00Z",
    )
    commit_step(
        "orders_api/pricing.py",
        'def calculate_tier_discount(tier: str) -> float:\n    discount_map = {}\n    return discount_map["default_tier_rate"]  # regression: missing key\n',
        "feat(orders-api): introduce tier discount lookup in order creation",
        "2026-11-28T16:00:00Z",
        "v0.2.1",
        "2026-11-28T17:45:00Z",
    )
    commit_step(
        "orders_api/stats.py",
        'def compute_checksum(iterations: int = 2_500_000) -> int:\n    acc = 0\n    for i in range(1, iterations + 1):\n        acc = (acc + (i * 2654435761)) % 1_000_000_007\n    return acc\n',
        "feat(orders-api): add integrity checksum computation to order statistics",
        "2026-11-29T08:30:00Z",
        "v0.2.2",
        "2026-11-29T09:10:00Z",
    )
    commit_step(
        "orders_api/pricing.py",
        'def calculate_tier_discount(tier: str) -> float:\n    discount_map = {"standard": 0.0, "plus": 0.05, "enterprise": 0.10}\n    return discount_map.get(tier, 0.0)\n',
        "fix(orders-api): safely default unknown tier in discount lookup",
        "2026-11-30T10:00:00Z",
        "v0.2.3",
        "2026-11-30T11:20:00Z",
    )

    deployments = [
        {
            "deployment_id": f"dep-{idx + 1:03d}",
            "service_name": "orders-api-sandbox",
            "commit_sha": c["commit_sha"],
            "environment": "sandbox",
            "deployment_timestamp": c["deployed_at"],
            "version": c["version"],
            "deployment_status": "succeeded",
            "synthetic": True,
        }
        for idx, c in enumerate(commits_meta)
    ]
    deployments_path.write_text(json.dumps(deployments, indent=2) + "\n", encoding="utf-8")
    return deployments


if __name__ == "__main__":
    result = init_git_fixture()
    print(f"Initialized Git fixture with {len(result)} commits and deployments.")
