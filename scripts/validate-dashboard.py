"""Phase 8 live Docker Compose Dashboard & Visualization validation script."""

import sys
from pathlib import Path

import httpx

BASE_URL = "http://localhost:18000"
FRONTEND_URL = "http://localhost:15173"


def main() -> int:
    with httpx.Client(timeout=15.0) as client:
        # 1. Frontend & Backend health
        fe = client.get(FRONTEND_URL)
        if fe.status_code != 200:
            print(f"FAIL: Frontend returned {fe.status_code}")
            return 1
        health = client.get(f"{BASE_URL}/api/v1/health")
        if health.status_code != 200:
            print(f"FAIL: Backend health returned {health.status_code}")
            return 1

        # 2. Authenticate as seeded investigator
        login = client.post(
            f"{BASE_URL}/api/v1/auth/login",
            json={"email": "investigator@opspilot.local", "password": "DevInvestigator123!"},
        )
        if login.status_code != 200:
            print(f"FAIL: Login returned {login.status_code}: {login.text}")
            return 1
        data = login.json()
        token = data["access_token"]
        ws_id = data["user"]["workspaces"][0]["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Validate all Phase 8 dashboard endpoints
        endpoints = [
            f"/api/v1/workspaces/{ws_id}/dashboard/overview?window=7d",
            f"/api/v1/workspaces/{ws_id}/dashboard/agents",
            f"/api/v1/workspaces/{ws_id}/dashboard/services",
            f"/api/v1/workspaces/{ws_id}/dashboard/usage",
            f"/api/v1/workspaces/{ws_id}/dashboard/search?q=metrics",
            f"/api/v1/workspaces/{ws_id}/remediation/approvals",
            f"/api/v1/workspaces/{ws_id}/observability/summary",
        ]
        for ep in endpoints:
            resp = client.get(f"{BASE_URL}{ep}", headers=headers)
            if resp.status_code != 200:
                print(f"FAIL: {ep} returned {resp.status_code}: {resp.text}")
                return 1
            print(f"PASS: {ep} -> 200 OK")

        ov = client.get(
            f"{BASE_URL}/api/v1/workspaces/{ws_id}/dashboard/overview?window=7d",
            headers=headers,
        ).json()
        print("Overview counts:", ov["counts"])

    print("Phase 8 live validation PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
