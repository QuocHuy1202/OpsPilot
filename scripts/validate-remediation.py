#!/usr/bin/env python3
"""Reproducible Phase 6 Live Remediation & Human Approval Validation script.

Validates INC-001 through INC-005 plus negative security cases on the live stack.
"""

import argparse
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
APPROVER_EMAIL = os.getenv("DEV_SEED_APPROVER_EMAIL", "approver@opspilot.local")
APPROVER_PASSWORD = os.getenv("DEV_SEED_APPROVER_PASSWORD", "DevApprover123!")
ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"

SCENARIO_SYMPTOMS: dict[str, tuple[str, str, str]] = {
    "INC-001": (
        "customer_orders",
        "High p95 latency on customer order lookups",
        "Observed slow DB query and elevated p95 latency on /api/orders/customer",
    ),
    "INC-002": (
        "create_order",
        "Elevated HTTP 500 errors on order creation",
        "Observed HTTP 500 KeyError regression on POST /api/orders after recent deployment",
    ),
    "INC-003": (
        "list_orders",
        "HTTP 503 database pool timeouts under load",
        "Observed connection pool exhaustion timeouts and HTTP 503 errors on /api/orders",
    ),
    "INC-004": (
        "create_order",
        "Order creation failing with HTTP 502 dependency errors",
        "Observed HTTP 502 downstream inventory dependency failure during POST /api/orders",
    ),
    "INC-005": (
        "order_statistics",
        "High CPU utilization and latency spike on statistics endpoint",
        "Observed elevated process CPU and p95 latency spike on GET /api/orders/statistics",
    ),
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
        json={
            "target": target,
            "concurrency": 6,
            "rps": 25,
            "duration_seconds": 3,
            "timeout_seconds": 2.5,
        },
    )
    r.raise_for_status()
    run_id = r.json()["run_id"]
    for _ in range(30):
        time.sleep(0.5)
        poll = client.get(
            f"/api/v1/workspaces/{ws_id}/sandbox/load-tests/{run_id}", headers=headers
        )
        poll.raise_for_status()
        if poll.json()["status"] != "running":
            return


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Phase 6 Remediation & Approval")
    parser.add_argument("--mode", choices=["test-provider", "litellm"], default="test-provider")
    args = parser.parse_args()

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "remediation-validation-report.json"

    if args.mode == "litellm" and not os.getenv("LLM_API_KEY", "").strip():
        blocked = {
            "generated_at": datetime.now(UTC).isoformat(),
            "execution_mode": "litellm",
            "status": "BLOCKED",
            "reason": "LLM_API_KEY is not configured; autonomous LLM remediation evaluation is BLOCKED.",
        }
        out_path.write_text(json.dumps(blocked, indent=2) + "\n", encoding="utf-8")
        print("BLOCKED: LLM_API_KEY is missing. Saved report to", out_path)
        return

    exec_mode = "deterministic_test" if args.mode == "test-provider" else "litellm"
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "execution_mode": exec_mode,
        "scenarios": [],
        "negative_security_checks": {},
        "metrics": {},
    }

    with httpx.Client(base_url=API_BASE, timeout=30.0) as client:
        inv_token, ws_id = _login(client, INVESTIGATOR_EMAIL, INVESTIGATOR_PASSWORD)
        app_token, _ = _login(client, APPROVER_EMAIL, APPROVER_PASSWORD)
        inv_h = {"Authorization": f"Bearer {inv_token}"}
        app_h = {"Authorization": f"Bearer {app_token}"}

        proj_id = client.get(f"/api/v1/workspaces/{ws_id}/projects", headers=inv_h).json()[0]["id"]
        client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()

        eligible_cnt = 0
        approved_cnt = 0
        executed_cnt = 0
        succeeded_cnt = 0
        postcond_cnt = 0
        self_apr_blocked = False
        unauth_exec_blocked = False

        for sc_id, (target, title, symptoms) in SCENARIO_SYMPTOMS.items():
            t0 = time.perf_counter()
            try:
                req = client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/request-activation",
                    headers=inv_h,
                    json={"duration_seconds": 120},
                ).json()
                client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/activate",
                    headers=app_h,
                    json={
                        "approval_id": req["id"],
                        "plan_hash": req["plan_hash"],
                        "duration_seconds": 120,
                    },
                ).raise_for_status()

                _run_load(client, ws_id, inv_h, target)

                inc = client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/incidents/from-symptoms",
                    headers=inv_h,
                    json={
                        "project_id": proj_id,
                        "severity": "high",
                        "title": title,
                        "observed_symptoms": symptoms,
                    },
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
                    poll = client.get(
                        f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}", headers=inv_h
                    )
                    poll.raise_for_status()
                    final_inv = poll.json()
                    if final_inv["status"] in (
                        "COMPLETED",
                        "INCONCLUSIVE",
                        "FAILED",
                        "CANCELLED",
                        "BUDGET_EXCEEDED",
                    ):
                        break

                rem_resp = client.post(
                    f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/remediation",
                    headers=inv_h,
                )
                rem_resp.raise_for_status()
                rem_data = rem_resp.json()
                eligibility = rem_data["eligibility"]["status"]
                plan = rem_data.get("plan")

                exec_status = "BLOCKED"
                post_outcome = "NONE"
                apr_status = "NONE"
                action_id = None

                if eligibility == "ELIGIBLE" and plan:
                    eligible_cnt += 1
                    plan_id = plan["plan_id"]
                    action_id = plan["steps"][0]["action_id"]

                    apr_req = client.post(
                        f"/api/v1/workspaces/{ws_id}/remediation/plans/{plan_id}/request-approval",
                        headers=inv_h,
                    )
                    apr_req.raise_for_status()
                    apr_id = apr_req.json()["approval_id"]

                    # Negative security check: investigator cannot self-approve
                    if not self_apr_blocked:
                        r_self = client.post(
                            f"/api/v1/workspaces/{ws_id}/remediation/approvals/{apr_id}/approve",
                            headers=inv_h,
                            json={"reason": "self-attempt"},
                        )
                        self_apr_blocked = r_self.status_code == 403

                    # Negative security check: cannot execute before approval
                    if not unauth_exec_blocked:
                        r_unauth = client.post(
                            f"/api/v1/workspaces/{ws_id}/remediation/plans/{plan_id}/execute",
                            headers=inv_h,
                        )
                        unauth_exec_blocked = r_unauth.status_code == 403

                    # Independent approver approves
                    apr_ok = client.post(
                        f"/api/v1/workspaces/{ws_id}/remediation/approvals/{apr_id}/approve",
                        headers=app_h,
                        json={"reason": "Approved in validation harness"},
                    )
                    apr_ok.raise_for_status()
                    apr_status = apr_ok.json()["status"]
                    approved_cnt += 1

                    # Execute approved plan
                    exec_resp = client.post(
                        f"/api/v1/workspaces/{ws_id}/remediation/plans/{plan_id}/execute",
                        headers=inv_h,
                    )
                    exec_resp.raise_for_status()
                    rep_json = exec_resp.json()
                    executed_cnt += 1
                    exec_obj = rep_json.get("execution") or {}
                    exec_status = exec_obj.get("status", "UNKNOWN")
                    if exec_status == "SUCCEEDED":
                        succeeded_cnt += 1
                    post_check = exec_obj.get("post_check") or {}
                    post_outcome = post_check.get("outcome", "NONE")
                    if post_check.get("postconditions_met"):
                        postcond_cnt += 1
            finally:
                client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h
                ).raise_for_status()

            elapsed = round(time.perf_counter() - t0, 2)
            entry = {
                "scenario_id": sc_id,
                "investigation_id": inv_id,
                "eligibility": eligibility,
                "action_id": action_id,
                "plan_id": plan["plan_id"] if plan else None,
                "plan_hash": plan["plan_hash"] if plan else None,
                "approval_status": apr_status,
                "execution_status": exec_status,
                "post_check_outcome": post_outcome,
                "duration_seconds": elapsed,
            }
            report["scenarios"].append(entry)
            print(
                f"{sc_id}: elig={eligibility} action={action_id} "
                f"apr={apr_status} exec={exec_status} post={post_outcome}"
            )

        n = len(SCENARIO_SYMPTOMS)
        report["negative_security_checks"] = {
            "self_approval_blocked": self_apr_blocked,
            "unapproved_execution_blocked": unauth_exec_blocked,
        }
        report["metrics"] = {
            "total_scenarios": n,
            "eligible_count": eligible_cnt,
            "approved_count": approved_cnt,
            "executed_count": executed_cnt,
            "succeeded_count": succeeded_cnt,
            "postconditions_met_count": postcond_cnt,
        }

    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved Remediation validation report to {out_path}")


if __name__ == "__main__":
    main()
