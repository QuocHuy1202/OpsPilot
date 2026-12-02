#!/usr/bin/env python3
"""Reproducible Phase 4 Multi-Agent validation script for INC-001 through INC-005."""

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

API_BASE = os.getenv("OPSPILOT_API_URL", "http://localhost:18000")
INVESTIGATOR_EMAIL = os.getenv("DEV_SEED_INVESTIGATOR_EMAIL", "investigator@opspilot.local")
INVESTIGATOR_PASSWORD = os.getenv("DEV_SEED_INVESTIGATOR_PASSWORD", "DevInvestigator123!")
APPROVER_EMAIL = os.getenv("DEV_SEED_APPROVER_EMAIL", "approver@opspilot.local")
APPROVER_PASSWORD = os.getenv("DEV_SEED_APPROVER_PASSWORD", "DevApprover123!")
ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"

SCENARIO_SYMPTOMS = {
    "INC-001": ("customer_orders", "High p95 latency on customer order lookups", "Observed slow DB query and elevated p95 latency on /api/orders/customer"),
    "INC-002": ("create_order", "Elevated HTTP 500 errors on order creation", "Observed HTTP 500 KeyError regression on POST /api/orders after recent deployment"),
    "INC-003": ("list_orders", "HTTP 503 database pool timeouts under load", "Observed connection pool exhaustion timeouts and HTTP 503 errors on /api/orders"),
    "INC-004": ("create_order", "Order creation failing with HTTP 502 dependency errors", "Observed HTTP 502 downstream inventory dependency failure during POST /api/orders"),
    "INC-005": ("order_statistics", "High CPU utilization and latency spike on statistics endpoint", "Observed elevated process CPU and p95 latency spike on GET /api/orders/statistics"),
}


def _login(client: httpx.Client, email: str, password: str) -> tuple[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], data["user"]["workspaces"][0]["workspace_id"]


def _run_load(client: httpx.Client, ws_id: str, headers: dict[str, str], target: str) -> None:
    r = client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/load-tests",
        headers=headers,
        json={"target": target, "concurrency": 6, "rps": 25, "duration_seconds": 3, "timeout_seconds": 2.5},
    )
    r.raise_for_status()
    run_id = r.json()["run_id"]
    for _ in range(30):
        time.sleep(0.5)
        poll = client.get(f"/api/v1/workspaces/{ws_id}/sandbox/load-tests/{run_id}", headers=headers)
        poll.raise_for_status()
        if poll.json()["status"] != "running":
            return


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Phase 4 Multi-Agent investigations")
    parser.add_argument("--mode", choices=["test-provider", "litellm"], default="test-provider")
    args = parser.parse_args()
    exec_mode = "deterministic_test" if args.mode == "test-provider" else "litellm"

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "generated_at": datetime.now(UTC).isoformat(),
        "execution_mode": exec_mode,
        "scenarios": [],
    }

    with httpx.Client(base_url=API_BASE, timeout=30.0) as client:
        inv_token, ws_id = _login(client, INVESTIGATOR_EMAIL, INVESTIGATOR_PASSWORD)
        app_token, _ = _login(client, APPROVER_EMAIL, APPROVER_PASSWORD)
        inv_h = {"Authorization": f"Bearer {inv_token}"}
        app_h = {"Authorization": f"Bearer {app_token}"}

        proj_id = client.get(f"/api/v1/workspaces/{ws_id}/projects", headers=inv_h).json()[0]["id"]
        client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()

        for sc_id, (target, title, symptoms) in SCENARIO_SYMPTOMS.items():
            t0 = time.perf_counter()
            req = client.post(
                f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/request-activation",
                headers=inv_h,
                json={"duration_seconds": 120},
            ).json()
            client.post(
                f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/activate",
                headers=app_h,
                json={"approval_id": req["id"], "plan_hash": req["plan_hash"], "duration_seconds": 120},
            ).raise_for_status()

            _run_load(client, ws_id, inv_h, target)

            inc = client.post(
                f"/api/v1/workspaces/{ws_id}/sandbox/incidents/from-symptoms",
                headers=inv_h,
                json={"project_id": proj_id, "severity": "high", "title": title, "observed_symptoms": symptoms},
            ).json()

            inv_resp = client.post(
                f"/api/v1/workspaces/{ws_id}/incidents/{inc['id']}/investigations",
                headers=inv_h,
                json={"execution_mode": exec_mode},
            )
            inv_resp.raise_for_status()
            inv_id = inv_resp.json()["id"]

            final_inv = inv_resp.json()
            for _ in range(90):
                time.sleep(1.0)
                poll = client.get(f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}", headers=inv_h)
                poll.raise_for_status()
                final_inv = poll.json()
                if final_inv["status"] in ("COMPLETED", "INCONCLUSIVE", "FAILED", "CANCELLED", "BUDGET_EXCEEDED"):
                    break

            tasks = client.get(f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/tasks", headers=inv_h).json()
            evidence = client.get(f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/evidence", headers=inv_h).json()
            client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()

            entry = {
                "scenario_id": sc_id,
                "investigation_id": inv_id,
                "execution_mode": exec_mode,
                "status": final_inv["status"],
                "selected_agents": [t["assigned_agent_id"] for t in tasks],
                "delegated_tasks": len(tasks),
                "plan_version": final_inv["plan_version"],
                "evidence_count": len(evidence),
                "critic_verdict": final_inv.get("critic_findings", {}).get("verdict"),
                "budget_snapshot": final_inv.get("budget_snapshot"),
                "duration_seconds": round(time.perf_counter() - t0, 2),
            }
            report["scenarios"].append(entry)
            print(f"{sc_id}: status={entry['status']} agents={entry['selected_agents']} evidence={entry['evidence_count']} critic={entry['critic_verdict']}")

    out_path = ARTIFACTS_DIR / "multi-agent-validation-report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
