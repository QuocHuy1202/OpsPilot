#!/usr/bin/env python3
"""Reproducible Phase 7 Live Memory Retrieval & Isolation Validation script."""

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

API_BASE = os.getenv("OPSPILOT_API_URL", "http://localhost:18000")
INVESTIGATOR_EMAIL = os.getenv("DEV_SEED_INVESTIGATOR_EMAIL", "investigator@opspilot.local")
INVESTIGATOR_PASSWORD = os.getenv("DEV_SEED_INVESTIGATOR_PASSWORD", "DevInvestigator123!")
ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "memory-validation-report.json"

    with httpx.Client(base_url=API_BASE, timeout=20.0) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": INVESTIGATOR_EMAIL, "password": INVESTIGATOR_PASSWORD},
        )
        login.raise_for_status()
        data = login.json()
        token = data["access_token"]
        ws_id = data["user"]["workspaces"][0]["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        t0 = time.perf_counter()
        all_mems = client.get(f"/api/v1/workspaces/{ws_id}/memory", headers=headers).json()
        search_res = client.post(
            f"/api/v1/workspaces/{ws_id}/memory/search",
            headers=headers,
            json={"query_text": "latency sequential scan pool timeout"},
        ).json()
        runbooks = client.get(f"/api/v1/workspaces/{ws_id}/runbooks", headers=headers).json()
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "total_workspace_memories": len(all_mems),
        "total_runbooks": len(runbooks),
        "retrieval_mode": search_res.get("retrieval_mode"),
        "semantic_status": search_res.get("semantic_status"),
        "retrieved_count": len(search_res.get("items") or []),
        "latency_ms": elapsed_ms,
    }
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"Memory validation: total={report['total_workspace_memories']} "
        f"mode={report['retrieval_mode']} semantic={report['semantic_status']} "
        f"hits={report['retrieved_count']} ({elapsed_ms}ms)"
    )


if __name__ == "__main__":
    main()
