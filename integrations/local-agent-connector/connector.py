"""Outbound-only Windows Local Agent Connector for OpsPilot Phase 11.

Pulls pending workspace tasks over HTTPS/HTTP from OpsPilot, checks local CLI
availability (never extracting credentials or running arbitrary shell commands),
and prints/relays structured task handoffs.
"""

import argparse
import os
import shutil
import time

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="OpsPilot Windows Local Agent Connector")
    parser.add_argument(
        "--api-url", default=os.getenv("OPSPILOT_API_URL", "http://localhost:18000")
    )
    parser.add_argument(
        "--email", default=os.getenv("OPSPILOT_EMAIL", "investigator@opspilot.local")
    )
    parser.add_argument("--password", default=os.getenv("OPSPILOT_PASSWORD", ""))
    parser.add_argument("--holder-id", default="windows-local-connector")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    if not args.password:
        print("ERROR: Set OPSPILOT_PASSWORD or pass --password.")
        return 2

    agy_bin = shutil.which("agy")
    codex_bin = shutil.which("codex")
    print(f"Connector starting | agy_cli={bool(agy_bin)} | codex_cli={bool(codex_bin)}")

    with httpx.Client(base_url=args.api_url, timeout=15.0) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": args.email, "password": args.password},
        )
        login.raise_for_status()
        data = login.json()
        token = data["access_token"]
        ws_id = data["user"]["workspaces"][0]["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        while True:
            pending = client.get(
                f"/api/v1/workspaces/{ws_id}/external-tasks/pending",
                headers=headers,
            )
            pending.raise_for_status()
            tasks = pending.json()
            print(f"[heartbeat] workspace={ws_id} pending_tasks={len(tasks)}")
            for t in tasks:
                print(
                    f"  - task_id={t['task_id']} role={t['assigned_agent_id']} "
                    f"status={t['status']} objective={t['objective'][:80]}"
                )
            if args.once:
                break
            time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
