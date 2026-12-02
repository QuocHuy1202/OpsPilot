"""Outbound-only Windows Local Project Connector for OpsPilot.

Runs on the Windows host (without mounting the host filesystem into Docker),
enforces explicit --allow-dir root containment, excludes sensitive files,
redacts secrets, and syncs bounded read-only project indexes to OpsPilot.
"""

import argparse
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.projects.discovery import scan_project_directory  # noqa: E402


def _is_under_allowed_roots(target: Path, allowed_roots: list[Path]) -> bool:
    target_real = Path(os.path.realpath(target))
    for root in allowed_roots:
        root_real = Path(os.path.realpath(root))
        try:
            target_real.relative_to(root_real)
            return True
        except ValueError:
            continue
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="OpsPilot Windows Local Project Connector")
    parser.add_argument(
        "--api-url", default=os.getenv("OPSPILOT_API_URL", "http://localhost:18000")
    )
    parser.add_argument(
        "--email", default=os.getenv("OPSPILOT_EMAIL", "investigator@opspilot.local")
    )
    parser.add_argument("--password", default=os.getenv("OPSPILOT_PASSWORD", ""))
    parser.add_argument("--holder-id", default="windows-project-connector")
    parser.add_argument(
        "--allow-dir",
        action="append",
        default=[],
        help="Explicitly authorized Windows directory (repeatable, e.g. --allow-dir D:\\FlowForgeCloud)",
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    if not args.password:
        print("ERROR: Set OPSPILOT_PASSWORD or pass --password.")
        return 2

    allowed_roots = [Path(os.path.realpath(p)) for p in args.allow_dir if Path(p).is_dir()]
    if not allowed_roots:
        print("ERROR: Provide at least one existing directory via --allow-dir.")
        return 2

    with httpx.Client(base_url=args.api_url, timeout=20.0) as client:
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
            hb = client.post(
                f"/api/v1/workspaces/{ws_id}/external-projects/connector/heartbeat",
                headers=headers,
                json={
                    "holder_id": args.holder_id,
                    "host_os": "windows",
                    "allowed_roots": [str(r) for r in allowed_roots],
                },
            )
            hb.raise_for_status()

            projects = client.get(
                f"/api/v1/workspaces/{ws_id}/external-projects",
                headers=headers,
            )
            projects.raise_for_status()

            for proj in projects.json():
                if proj["status"] in ("DISCONNECTED", "REVOKED"):
                    continue
                proj_path = Path(proj["root_path"])
                if not _is_under_allowed_roots(proj_path, allowed_roots):
                    print(f"[skip] Unauthorized directory (not in --allow-dir): {proj_path}")
                    continue
                if not proj_path.is_dir():
                    print(f"[skip] Directory not found on host: {proj_path}")
                    continue

                scan = scan_project_directory(proj_path)
                sync_resp = client.post(
                    f"/api/v1/workspaces/{ws_id}/external-projects/{proj['id']}/sync",
                    headers=headers,
                    json=scan,
                )
                sync_resp.raise_for_status()
                print(
                    f"[synced] {proj['name']} ({proj_path}) -> "
                    f"{scan['detected_stack']['file_count_indexed']} files"
                )

            if args.once:
                break
            time.sleep(10)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
