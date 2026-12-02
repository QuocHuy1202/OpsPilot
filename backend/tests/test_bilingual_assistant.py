"""Tests for bilingual (EN/VI accented & unaccented) Assistant NLU and natural synthesis."""

import pytest
from httpx import AsyncClient

from app.assistant.intent_router import classify_intent
from app.assistant.language import detect_language, normalize_vi_en


async def _login_headers(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_bilingual_vietnamese_and_english_intent_classification() -> None:
    assert (
        normalize_vi_en("Kiểm tra hệ thống xem có ổn không?")
        == "kiem tra he thong xem co on khong?"
    )
    assert detect_language("xin chao") == "vi"
    assert detect_language("Check system health") == "en"

    assert classify_intent(message="xin chao", has_active_investigation=False).intent == "GREETING"
    assert classify_intent(message="Xin chào.", has_active_investigation=False).intent == "GREETING"
    assert classify_intent(message="Hello", has_active_investigation=False).intent == "GREETING"

    assert (
        classify_intent(message="Bạn có thể làm gì?", has_active_investigation=False).intent
        == "CAPABILITY_QUESTION"
    )
    assert (
        classify_intent(
            message="kiểm tra hệ thống xem có ổn không", has_active_investigation=False
        ).intent
        == "SYSTEM_HEALTH_CHECK"
    )
    assert (
        classify_intent(
            message="Xem các bản triển khai gần đây", has_active_investigation=False
        ).intent
        == "DEPLOYMENT_REVIEW"
    )
    assert (
        classify_intent(
            message="Kiểm tra database giúp tôi.", has_active_investigation=False
        ).intent
        == "DATABASE_ANALYSIS"
    )
    assert (
        classify_intent(message="Tại sao API chạy chậm?", has_active_investigation=False).intent
        == "CLARIFICATION_REQUIRED"
    )


@pytest.mark.asyncio
async def test_bilingual_assistant_end_to_end_responses(
    seeded_client: tuple[AsyncClient, dict[str, str]],
) -> None:
    client, ctx = seeded_client
    ws_id = ctx["primary_ws_id"]
    inv_headers = await _login_headers(
        client, ctx["investigator_email"], ctx["investigator_password"]
    )

    c_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations",
        headers=inv_headers,
        json={"title": "Bilingual Test"},
    )
    assert c_resp.status_code == 200
    conv_id = c_resp.json()["id"]

    # 1. Unaccented Vietnamese greeting -> natural Vietnamese greeting (no tool calls)
    g1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={"content": "xin chao"},
    )
    assert g1.status_code == 200
    assert "Xin chào!" in g1.json()["assistant_message"]["content"]
    assert g1.json()["run"]["intent"] == "GREETING"

    # 2. Vietnamese system-wide health check
    h1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={"content": "kiểm tra hệ thống xem có ổn không"},
    )
    assert h1.status_code == 200
    assert "dịch vụ" in h1.json()["assistant_message"]["content"]
    assert h1.json()["run"]["intent"] == "SYSTEM_HEALTH_CHECK"

    # 3. Vietnamese recent deployments review (must NOT hit generic fallback)
    d1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={"content": "Xem các bản triển khai gần đây"},
    )
    assert d1.status_code == 200
    assert "OpsPilot Assistant is ready" not in d1.json()["assistant_message"]["content"]
    assert d1.json()["run"]["intent"] == "DEPLOYMENT_REVIEW"

    # 4. Antigravity Interactive mode for general semantic reasoning -> WAITING_FOR_USER -> submit-response
    ag = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/conversations/{conv_id}/messages",
        headers=inv_headers,
        json={
            "content": "Phân tích kiến trúc tổng thể giúp tôi",
            "execution_mode": "antigravity_interactive",
        },
    )
    assert ag.status_code == 200
    assert ag.json()["run"]["status"] == "WAITING_FOR_USER"
    run_id = ag.json()["run"]["id"]

    sub = await client.post(
        f"/api/v1/workspaces/{ws_id}/assistant/runs/{run_id}/submit-response",
        headers=inv_headers,
        json={"content": "Đây là phân tích kiến trúc thực tế từ Antigravity AI."},
    )
    assert sub.status_code == 200
    assert "Antigravity AI" in sub.json()["content"]
