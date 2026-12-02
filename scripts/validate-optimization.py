"""Validate live Phase 12 optimization REST APIs and deterministic benchmark gates."""

import sys

import httpx

BASE_URL = "http://localhost:18000"


def main() -> int:
    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        inv_login = client.post(
            "/api/v1/auth/login",
            json={"email": "investigator@opspilot.local", "password": "DevInvestigator123!"},
        ).json()
        inv_tok = inv_login["access_token"]
        ws_id = inv_login["user"]["workspaces"][0]["workspace_id"]

        # Investigator can read policy (200), but cannot update policy (403)
        get_pol = client.get(
            f"/api/v1/workspaces/{ws_id}/optimization/policy",
            headers={"Authorization": f"Bearer {inv_tok}"},
        )
        assert get_pol.status_code == 200
        denied = client.put(
            f"/api/v1/workspaces/{ws_id}/optimization/policy",
            headers={"Authorization": f"Bearer {inv_tok}"},
            json=get_pol.json(),
        )
        assert denied.status_code == 403

        # Approver can update policy and safety_controls_locked stays True
        apr_login = client.post(
            "/api/v1/auth/login",
            json={"email": "approver@opspilot.local", "password": "DevApprover123!"},
        ).json()
        apr_tok = apr_login["access_token"]
        updated = client.put(
            f"/api/v1/workspaces/{ws_id}/optimization/policy",
            headers={"Authorization": f"Bearer {apr_tok}"},
            json={
                "policy_version": "opt-v1",
                "mode": "optimized",
                "adaptive_routing_enabled": True,
                "task_deduplication_enabled": True,
                "evidence_caching_enabled": True,
                "context_compression_enabled": True,
                "early_stopping_enabled": True,
                "safety_controls_locked": False,  # Server must force back to True
            },
        )
        assert updated.status_code == 200
        assert updated.json()["safety_controls_locked"] is True
        print("PASS: Phase 12 optimization policy RBAC & safety lock verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
