#!/usr/bin/env python3
"""Reproducible Phase 3 tool & scenario-evidence validation script."""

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

BASELINE_TOOL_CALLS: list[tuple[str, dict]] = [
    ("get_service_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
    ("get_api_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
    ("get_system_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 15}),
    ("query_prometheus", {"metric_name": "orders_http_requests_total", "lookback_minutes": 15}),
    ("get_service_logs", {"service_name": "orders-api-sandbox", "limit": 10}),
    ("search_logs", {"service_name": "orders-api-sandbox", "http_status": 200, "limit": 5}),
    ("get_error_summary", {"service_name": "orders-api-sandbox", "limit": 100}),
    ("get_database_stats", {}),
    ("get_slow_queries", {"limit": 5}),
    ("get_connection_pool_stats", {}),
    ("get_table_indexes", {"table_name": "orders"}),
    ("explain_query", {"template_id": "customer_orders_lookup", "analyze": True}),
    ("get_recent_commits", {"limit": 5}),
    ("get_git_diff", {"base_rev": "HEAD~2", "target_rev": "HEAD~1"}),
    ("get_recent_deployments", {"service_name": "orders-api-sandbox", "limit": 5}),
    ("get_source_file", {"file_path": "orders_api/pricing.py", "revision": "HEAD", "start_line": 1, "end_line": 20}),
    ("check_service_health", {"service_name": "orders-api-sandbox"}),
    ("get_service_dependencies", {"service_name": "orders-api-sandbox"}),
    ("probe_endpoint", {"service_name": "orders-api-sandbox", "path": "/api/orders/statistics"}),
    ("get_request_trace", {"service_name": "orders-api-sandbox", "limit": 10}),
]

SCENARIO_EVIDENCE_TOOLS: dict[str, tuple[str, list[tuple[str, dict]]]] = {
    "INC-001": (
        "customer_orders",
        [
            ("get_api_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 5}),
            ("get_table_indexes", {"table_name": "orders"}),
            ("explain_query", {"template_id": "customer_orders_lookup", "analyze": True}),
        ],
    ),
    "INC-002": (
        "create_order",
        [
            ("get_error_summary", {"service_name": "orders-api-sandbox", "limit": 100}),
            ("get_git_diff", {"base_rev": "HEAD~3", "target_rev": "HEAD~2"}),
        ],
    ),
    "INC-003": (
        "list_orders",
        [
            ("get_connection_pool_stats", {}),
            ("get_error_summary", {"service_name": "orders-api-sandbox", "limit": 100}),
        ],
    ),
    "INC-004": (
        "create_order",
        [
            ("check_service_health", {"service_name": "inventory-service-sandbox"}),
            ("get_service_dependencies", {"service_name": "orders-api-sandbox"}),
        ],
    ),
    "INC-005": (
        "order_statistics",
        [
            ("get_system_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 5}),
            ("get_api_metrics", {"service_name": "orders-api-sandbox", "lookback_minutes": 5}),
            ("get_database_stats", {}),
        ],
    ),
}


def _login(client: httpx.Client, email: str, password: str) -> tuple[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], data["user"]["workspaces"][0]["workspace_id"]


def _exec_rest_tool(
    client: httpx.Client, ws_id: str, headers: dict[str, str], name: str, args: dict
) -> dict:
    resp = client.post(
        f"/api/v1/workspaces/{ws_id}/tools/{name}/execute",
        headers=headers,
        json={"arguments": args},
    )
    resp.raise_for_status()
    return resp.json()


def _run_load(
    client: httpx.Client, ws_id: str, headers: dict[str, str], target: str
) -> dict:
    resp = client.post(
        f"/api/v1/workspaces/{ws_id}/sandbox/load-tests",
        headers=headers,
        json={"target": target, "concurrency": 6, "rps": 25, "duration_seconds": 3, "timeout_seconds": 2.5},
    )
    resp.raise_for_status()
    run_id = resp.json()["run_id"]
    for _ in range(30):
        time.sleep(0.5)
        r = client.get(f"/api/v1/workspaces/{ws_id}/sandbox/load-tests/{run_id}", headers=headers)
        r.raise_for_status()
        if r.json()["status"] != "running":
            return r.json()
    raise TimeoutError("Load test timed out")


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {"generated_at": datetime.now(UTC).isoformat(), "tools": [], "mcp": {}, "scenarios": []}

    with httpx.Client(base_url=API_BASE, timeout=20.0) as client:
        inv_token, ws_id = _login(client, INVESTIGATOR_EMAIL, INVESTIGATOR_PASSWORD)
        app_token, _ = _login(client, APPROVER_EMAIL, APPROVER_PASSWORD)
        inv_h = {"Authorization": f"Bearer {inv_token}"}
        app_h = {"Authorization": f"Bearer {app_token}"}

        client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()
        # Generate a few baseline requests so Prometheus/logs/traces have fresh data
        _run_load(client, ws_id, inv_h, "customer_orders")

        for tool_name, args in BASELINE_TOOL_CALLS:
            res = _exec_rest_tool(client, ws_id, inv_h, tool_name, args)
            entry = {
                "tool_name": res["tool_name"],
                "tool_version": res["tool_version"],
                "status": res["status"],
                "duration_ms": res["duration_ms"],
                "evidence_count": len(res.get("evidence", [])),
                "source": res["source"],
                "error": res.get("error"),
            }
            report["tools"].append(entry)
            print(f"TOOL {tool_name}: {entry['status']} ({entry['duration_ms']}ms)")

        # MCP verification
        mcp_init = client.post(
            f"/api/v1/workspaces/{ws_id}/mcp",
            headers=inv_h,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        ).json()
        mcp_list = client.post(
            f"/api/v1/workspaces/{ws_id}/mcp",
            headers=inv_h,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        ).json()
        mcp_call = client.post(
            f"/api/v1/workspaces/{ws_id}/mcp",
            headers=inv_h,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "check_service_health", "arguments": {"service_name": "orders-api-sandbox"}},
            },
        ).json()
        report["mcp"] = {
            "server_name": mcp_init["result"]["serverInfo"]["name"],
            "tools_listed": len(mcp_list["result"]["tools"]),
            "call_is_error": mcp_call["result"]["isError"],
        }
        print(f"MCP: {report['mcp']}")

        # Scenario evidence validation
        for sc_id, (target, sc_tools) in SCENARIO_EVIDENCE_TOOLS.items():
            req_act = client.post(
                f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/request-activation",
                headers=inv_h,
                json={"duration_seconds": 60},
            ).json()
            client.post(
                f"/api/v1/workspaces/{ws_id}/sandbox/scenarios/{sc_id}/activate",
                headers=app_h,
                json={"approval_id": req_act["id"], "plan_hash": req_act["plan_hash"], "duration_seconds": 60},
            ).raise_for_status()

            _run_load(client, ws_id, inv_h, target)
            collected = []
            for t_name, t_args in sc_tools:
                r = _exec_rest_tool(client, ws_id, inv_h, t_name, t_args)
                collected.append({"tool": t_name, "status": r["status"], "evidence_count": len(r.get("evidence", []))})

            client.post(f"/api/v1/workspaces/{ws_id}/sandbox/reset", headers=inv_h).raise_for_status()
            all_ok = all(c["status"] in ("SUCCESS", "PARTIAL_SUCCESS") for c in collected)
            report["scenarios"].append({"scenario_id": sc_id, "status": "PASSED" if all_ok else "FAILED", "evidence": collected})
            print(f"SCENARIO {sc_id}: {'PASSED' if all_ok else 'FAILED'}")

    out_path = ARTIFACTS_DIR / "tool-validation-report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
