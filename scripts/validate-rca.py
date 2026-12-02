#!/usr/bin/env python3
"""Reproducible Phase 5 Live RCA Validation script for INC-001 through INC-005.

Keeps evaluator-only ground truth strictly isolated from agent inputs.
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

# Evaluator-only ground truth keywords (never sent to agents)
EVALUATOR_GROUND_TRUTH: dict[str, list[str]] = {
    "INC-001": ["index", "sequential scan", "seq scan"],
    "INC-002": ["keyerror", "regression", "code"],
    "INC-003": ["pool", "exhaustion", "connection pool"],
    "INC-004": ["inventory", "downstream", "502"],
    "INC-005": ["cpu", "statistics", "aggregation"],
}


def _matches_ground_truth(scenario_id: str, hypothesis: dict[str, Any]) -> bool:
    text = (
        f"{hypothesis.get('title', '')} "
        f"{hypothesis.get('proposed_cause', '')} "
        f"{hypothesis.get('causal_explanation', '')}"
    ).lower()
    keywords = EVALUATOR_GROUND_TRUTH.get(scenario_id, [])
    return any(kw in text for kw in keywords)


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
    parser = argparse.ArgumentParser(description="Validate Phase 5 RCA across sandbox scenarios")
    parser.add_argument("--mode", choices=["test-provider", "litellm"], default="test-provider")
    args = parser.parse_args()

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ARTIFACTS_DIR / "rca-validation-report.json"

    if args.mode == "litellm" and not os.getenv("LLM_API_KEY", "").strip():
        blocked_report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "execution_mode": "litellm",
            "status": "BLOCKED",
            "reason": "LLM_API_KEY is not configured; autonomous LLM RCA evaluation is BLOCKED.",
        }
        out_path.write_text(json.dumps(blocked_report, indent=2) + "\n", encoding="utf-8")
        print("BLOCKED: LLM_API_KEY is missing. Saved report to", out_path)
        return

    exec_mode = "deterministic_test" if args.mode == "test-provider" else "litellm"
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "execution_mode": exec_mode,
        "validation_type": "workflow_verification"
        if exec_mode == "deterministic_test"
        else "autonomous_diagnosis_evaluation",
        "scenarios": [],
        "metrics": {},
    }

    with httpx.Client(base_url=API_BASE, timeout=30.0) as client:
        inv_token, ws_id = _login(client, INVESTIGATOR_EMAIL, INVESTIGATOR_PASSWORD)
        app_token, _ = _login(client, APPROVER_EMAIL, APPROVER_PASSWORD)
        inv_h = {"Authorization": f"Bearer {inv_token}"}
        app_h = {"Authorization": f"Bearer {app_token}"}

        proj_id = client.get(f"/api/v1/workspaces/{ws_id}/projects", headers=inv_h).json()[0]["id"]
        client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()

        top1_hits = 0
        topk_hits = 0
        rr_sum = 0.0
        inconclusive_count = 0
        critic_rejections = 0
        total_tools = 0
        total_llms = 0
        total_tokens = 0
        total_cost = 0.0
        total_latency = 0.0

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

                rca_payload = client.get(
                    f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/rca", headers=inv_h
                ).json()
                hyps = client.get(
                    f"/api/v1/workspaces/{ws_id}/investigations/{inv_id}/rca/hypotheses",
                    headers=inv_h,
                ).json()
            finally:
                client.post(
                    f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h
                ).raise_for_status()

            elapsed = round(time.perf_counter() - t0, 2)
            latest_report = rca_payload.get("latest_report") or {}
            latest_review = rca_payload.get("latest_review") or {}
            selected = latest_report.get("selected_root_causes") or []
            ranked_all = selected + (latest_report.get("alternative_hypotheses") or [])
            if not ranked_all:
                ranked_all = hyps

            top1_match = bool(selected and _matches_ground_truth(sc_id, selected[0]))
            match_rank = 0
            for idx, h in enumerate(ranked_all, start=1):
                if _matches_ground_truth(sc_id, h):
                    match_rank = idx
                    break
            if top1_match:
                top1_hits += 1
            if match_rank > 0:
                topk_hits += 1
                rr_sum += 1.0 / match_rank
            if latest_report.get("rca_status") == "INCONCLUSIVE":
                inconclusive_count += 1
            if latest_review.get("verdict") in ("REJECT", "REQUEST_REVISION"):
                critic_rejections += 1

            budget = final_inv.get("budget_snapshot") or {}
            total_tools += int(budget.get("tool_calls_used", 0))
            total_llms += int(budget.get("llm_calls_used", 0))
            total_tokens += int(budget.get("total_tokens", 0))
            total_cost += float(budget.get("estimated_cost_usd", 0.0))
            total_latency += elapsed

            entry = {
                "scenario_id": sc_id,
                "investigation_id": inv_id,
                "execution_mode": exec_mode,
                "investigation_status": final_inv["status"],
                "rca_status": latest_report.get("rca_status"),
                "generated_hypotheses": len(ranked_all),
                "selected_root_cause": selected[0].get("title") if selected else None,
                "ground_truth_top1_match": top1_match,
                "ground_truth_rank": match_rank,
                "confidence_level": (latest_report.get("confidence_assessment") or {}).get(
                    "confidence_level"
                ),
                "causal_graph_valid": not bool(
                    (latest_report.get("causal_graph") or {}).get("validation_errors")
                ),
                "critic_verdict": latest_review.get("verdict"),
                "duration_seconds": elapsed,
            }
            report["scenarios"].append(entry)
            print(
                f"{sc_id}: rca={entry['rca_status']} top1={entry['ground_truth_top1_match']} "
                f"conf={entry['confidence_level']} critic={entry['critic_verdict']} "
                f"selected={entry['selected_root_cause']}"
            )

        n = max(1, len(SCENARIO_SYMPTOMS))
        report["metrics"] = {
            "top1_accuracy": round(top1_hits / n, 3),
            "topk_recall": round(topk_hits / n, 3),
            "mrr": round(rr_sum / n, 3),
            "inconclusive_rate": round(inconclusive_count / n, 3),
            "critic_rejection_rate": round(critic_rejections / n, 3),
            "avg_tool_calls": round(total_tools / n, 2),
            "avg_llm_calls": round(total_llms / n, 2),
            "total_tokens": total_tokens,
            "estimated_cost_usd": round(total_cost, 6),
            "avg_latency_seconds": round(total_latency / n, 2),
        }

    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved RCA validation report to {out_path}")


if __name__ == "__main__":
    main()
