#!/usr/bin/env python3
"""Reproducible end-to-end scenario validation script for INC-001 through INC-005."""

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

SCENARIO_LOAD_TARGETS = {
    "INC-001": ("customer_orders", 10, 40, 5),
    "INC-002": ("create_order", 4, 15, 4),
    "INC-003": ("list_orders", 12, 40, 4),
    "INC-004": ("create_order", 4, 15, 4),
    "INC-005": ("order_statistics", 4, 15, 4),
}


def _login(client: httpx.Client, email: str, password: str) -> tuple[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    resp.raise_for_status()
    data = resp.json()
    ws_id = data["user"]["workspaces"][0]["workspace_id"]
    return data["access_token"], ws_id


def _run_load(
    client: httpx.Client,
    ws_id: str,
    inv_headers: dict[str, str],
    target: str,
    concurrency: int,
    rps: int,
    duration: int,
) -> dict:
    resp = client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/load-tests",
        headers=inv_headers,
        json={
            "target": target,
            "concurrency": concurrency,
            "rps": rps,
            "duration_seconds": duration,
            "timeout_seconds": 3.0,
        },
    )
    resp.raise_for_status()
    run_id = resp.json()["run_id"]
    for _ in range(60):
        time.sleep(1.0)
        poll = client.get(
            f"/api/v1/workspaces/{ws_id}/sandbox/load-tests/{run_id}",
            headers=inv_headers,
        )
        poll.raise_for_status()
        body = poll.json()
        if body["status"] != "running":
            return body
    raise TimeoutError(f"Load test {run_id} did not finish in time")


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "generated_at": datetime.now(UTC).isoformat(),
        "api_base": API_BASE,
        "scenarios": [],
    }

    with httpx.Client(base_url=API_BASE, timeout=15.0) as client:
        inv_token, ws_id = _login(client, INVESTIGATOR_EMAIL, INVESTIGATOR_PASSWORD)
        app_token, _ = _login(client, APPROVER_EMAIL, APPROVER_PASSWORD)
        inv_h = {"Authorization": f"Bearer {inv_token}"}
        app_h = {"Authorization": f"Bearer {app_token}"}

        # Ensure clean baseline start
        client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()

        for scenario_id, (target, conc, rps, dur) in SCENARIO_LOAD_TARGETS.items():
            t0 = time.perf_counter()
            entry: dict = {"scenario_id": scenario_id, "target": target}
            try:
                baseline = _run_load(client, ws_id, inv_h, target, conc, rps, dur)
                entry["baseline"] = baseline

                req_act = client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{scenario_id}/request-activation",
                    headers=inv_h,
                    json={"duration_seconds": 90},
                )
                req_act.raise_for_status()
                appr = req_act.json()

                act = client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{scenario_id}/activate",
                    headers=app_h,
                    json={
                        "approval_id": appr["id"],
                        "plan_hash": appr["plan_hash"],
                        "duration_seconds": 90,
                    },
                )
                act.raise_for_status()
                entry["activation_status"] = act.json()["lifecycle"]

                fault = _run_load(client, ws_id, inv_h, target, conc, rps, dur)
                entry["fault_state"] = fault

                rst = client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h)
                rst.raise_for_status()
                entry["reset_lifecycle"] = rst.json()["lifecycle"]

                recovery = _run_load(client, ws_id, inv_h, target, conc, rps, dur)
                entry["recovery"] = recovery

                # Evaluate symptom reproduction & recovery relative to baseline
                if scenario_id in ("INC-001", "INC-005"):
                    symptom_ok = fault["p95_latency_ms"] > baseline["p95_latency_ms"]
                    recovered_ok = recovery["p95_latency_ms"] < fault["p95_latency_ms"]
                else:
                    symptom_ok = fault["failed_requests"] > 0
                    recovered_ok = recovery["failed_requests"] == 0

                entry["validation_status"] = "PASSED" if (symptom_ok and recovered_ok) else "FAILED"
            except Exception as exc:
                entry["validation_status"] = "FAILED"
                entry["error"] = str(exc)
                try:
                    client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h)
                except Exception:
                    pass
            entry["duration_seconds"] = round(time.perf_counter() - t0, 2)
            report["scenarios"].append(entry)
            print(f"{scenario_id}: {entry['validation_status']} ({entry['duration_seconds']}s)")

    out_file = ARTIFACTS_DIR / "validation-report.json"
    out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved report to {out_file}")


if __name__ == "__main__":
    main()
