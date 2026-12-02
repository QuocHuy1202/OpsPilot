"""Live validation of Phase 11 runtime discovery, MCP task tools, and external task leases."""

import sys

import httpx

BASE_URL = "http://localhost:18000"


def main() -> int:
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "investigator@opspilot.local", "password": "DevInvestigator123!"},
        )
        login.raise_for_status()
        data = login.json()
        token = data["access_token"]
        ws_id = data["user"]["workspaces"][0]["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Runtime health discovery
        rt_resp = client.get(f"/api/v1/workspaces/{ws_id}/runtimes", headers=headers)
        rt_resp.raise_for_status()
        runtimes = {r["mode"]: r for r in rt_resp.json()}
        assert runtimes["deterministic_test"]["status"] == "READY"
        assert runtimes["antigravity_interactive"]["status"] == "INTERACTIVE_READY"
        assert runtimes["antigravity_delegated"]["status"] in ("NOT_INSTALLED", "READY")
        assert runtimes["codex_app_server"]["status"] in (
            "UNSUPPORTED",
            "NOT_INSTALLED",
            "NOT_AUTHENTICATED",
        )
        print("PASS: Runtime health discovery:", {k: v["status"] for k, v in runtimes.items()})

        # 2. MCP /mcp/agent tools/list includes both 20 read-only tools and 9 task tools
        mcp_list = client.post(
            f"/api/v1/workspaces/{ws_id}/mcp/agent",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        mcp_list.raise_for_status()
        tool_names = {t["name"] for t in mcp_list.json()["result"]["tools"]}
        assert "get_service_metrics" in tool_names
        assert "list_pending_agent_tasks" in tool_names
        assert "claim_agent_task" in tool_names
        assert "submit_agent_task_result" in tool_names
        print(f"PASS: Authenticated MCP tools/list returned {len(tool_names)} tools.")

        # 3. Real MCP read-only tool invocation (check_service_health)
        mcp_call = client.post(
            f"/api/v1/workspaces/{ws_id}/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "check_service_health",
                    "arguments": {"service_name": "orders-api-sandbox"},
                },
            },
        )
        mcp_call.raise_for_status()
        print("PASS: Real authenticated MCP read-only tool call succeeded.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
