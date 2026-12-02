"""Natural, evidence-grounded bilingual (VI/EN) response synthesis for OpsPilot Assistant."""

from typing import Any, Literal


def synthesize_greeting(lang: Literal["vi", "en"], runtime_mode: str) -> str:
    if lang == "vi":
        mode_note = (
            "Hiện tại bạn đang ở chế độ kiểm thử ngoại tuyến."
            if runtime_mode == "deterministic_test"
            else f"Runtime hiện tại: {runtime_mode}."
        )
        return (
            "Xin chào! Tôi là OpsPilot, trợ lý vận hành hệ thống của bạn.\n\n"
            "Bạn có thể nhờ tôi kiểm tra sức khỏe toàn hệ thống, xem các bản triển khai gần đây, "
            "phân tích cơ sở dữ liệu, hoặc điều tra nguyên nhân sự cố. "
            f"{mode_note}"
        )
    return (
        "Hello! I am OpsPilot, your operations assistant.\n\n"
        "You can ask me to check system health, review recent deployments, analyze database "
        "performance, or investigate an incident."
    )


def synthesize_capability(lang: Literal["vi", "en"], runtime_mode: str) -> str:
    if lang == "vi":
        return (
            "Tôi có thể hỗ trợ bạn các việc sau:\n"
            "- Kiểm tra sức khỏe toàn hệ thống hoặc từng dịch vụ cụ thể\n"
            "- Xem các bản triển khai gần đây, nhật ký lỗi và truy vấn cơ sở dữ liệu chậm\n"
            "- Khởi chạy điều tra sự cố đa tác nhân để tìm nguyên nhân gốc rễ\n"
            "- Kiểm tra phê duyệt đang chờ và phân tích mã nguồn dự án ngoài (chỉ đọc)\n\n"
            f"Lưu ý: Chế độ thực thi hiện tại là `{runtime_mode}`."
        )
    return (
        "Here is what I can help you with:\n"
        "- Check system-wide or service-specific health\n"
        "- Review recent deployments, error logs, and slow database queries\n"
        "- Run Multi-Agent root cause investigations\n"
        "- Review pending remediation approvals and analyze connected external projects (read-only)\n\n"
        f"Note: Current execution mode is `{runtime_mode}`."
    )


def synthesize_clarification(lang: Literal["vi", "en"]) -> str:
    if lang == "vi":
        return (
            "Bạn muốn kiểm tra hoặc điều tra dịch vụ nào? "
            "Ví dụ: orders-api-sandbox, inventory-api-sandbox, hoặc payments-api-sandbox."
        )
    return (
        "Which service would you like me to check or investigate? "
        "For example: orders-api-sandbox, inventory-api-sandbox, or payments-api-sandbox."
    )


def synthesize_system_health(
    lang: Literal["vi", "en"],
    checks: list[dict[str, Any]],
) -> str:
    if not checks:
        return (
            "Chưa có dịch vụ nào được đăng ký trong không gian làm việc này để kiểm tra."
            if lang == "vi"
            else "No registered services were found in this workspace to check."
        )
    healthy = [c["service"] for c in checks if c["health"] == "healthy"]
    degraded = [c["service"] for c in checks if c["health"] == "degraded"]
    unavailable = [c["service"] for c in checks if c["health"] == "unavailable"]

    if lang == "vi":
        parts = [f"Đã kiểm tra sức khỏe cho {len(checks)} dịch vụ trong hệ thống:"]
        if healthy:
            parts.append(f"- Hoạt động bình thường ({len(healthy)}): {', '.join(healthy)}")
        if degraded:
            parts.append(f"- Đang suy giảm ({len(degraded)}): {', '.join(degraded)}")
        if unavailable:
            parts.append(
                f"- Chưa có dữ liệu giám sát ({len(unavailable)}): {', '.join(unavailable)} "
                "(thiếu telemetry không được coi là khỏe mạnh)"
            )
        if degraded:
            parts.append(
                "\nKhuyến nghị: Bạn có thể yêu cầu tôi điều tra chi tiết dịch vụ đang suy giảm."
            )
        return "\n".join(parts)

    parts = [f"Checked health across {len(checks)} registered service(s):"]
    if healthy:
        parts.append(f"- Healthy ({len(healthy)}): {', '.join(healthy)}")
    if degraded:
        parts.append(f"- Degraded ({len(degraded)}): {', '.join(degraded)}")
    if unavailable:
        parts.append(
            f"- Telemetry unavailable ({len(unavailable)}): {', '.join(unavailable)} "
            "(missing telemetry is never treated as healthy)"
        )
    return "\n".join(parts)


def synthesize_tool_response(
    *,
    lang: Literal["vi", "en"],
    intent: str,
    service: str,
    status: str,
    data: dict[str, Any],
    error_msg: str | None = None,
) -> str:
    if status != "SUCCESS":
        if lang == "vi":
            return (
                f"Đã thử kiểm tra cho dịch vụ {service} nhưng dữ liệu hiện chưa khả dụng "
                f"({error_msg or status}). Hãy kiểm tra kết nối dịch vụ hoặc xem chi tiết kỹ thuật bên dưới."
            )
        return (
            f"Attempted to inspect {service}, but telemetry is currently unavailable "
            f"({error_msg or status})."
        )

    if intent == "DEPLOYMENT_REVIEW":
        commits = data.get("commits") or data.get("deployments") or []
        count = len(commits) if isinstance(commits, list) else 0
        if lang == "vi":
            return (
                f"Đã kiểm tra lịch sử triển khai và thay đổi gần đây của {service}. "
                f"Ghi nhận {count} mục gần nhất trong nhật ký phát hành.\n\n"
                "Khuyến nghị: Mở phần chi tiết kỹ thuật bên dưới để xem mã commit hoặc nhờ tôi "
                "điều tra nếu bạn nghi ngờ lỗi sau khi phát hành."
            )
        return (
            f"Reviewed recent deployments and commits for {service}. "
            f"Found {count} recent item(s).\n\n"
            "Next step: Expand technical details below or ask me to investigate a suspected regression."
        )

    if intent == "DATABASE_ANALYSIS":
        queries = data.get("slow_queries") or data.get("queries") or []
        count = len(queries) if isinstance(queries, list) else 0
        if lang == "vi":
            return (
                f"Đã kiểm tra hiệu năng cơ sở dữ liệu cho {service}. "
                f"Ghi nhận {count} truy vấn chậm cần lưu ý.\n\n"
                + (
                    "Khuyến nghị: Yêu cầu tôi điều tra chi tiết để xác định nguyên nhân gốc rễ (ví dụ thiếu index hoặc nghẽn connection pool)."
                    if count > 0
                    else "Hiện chưa ghi nhận truy vấn chậm bất thường."
                )
            )
        return f"Inspected database performance for {service}. Found {count} slow query record(s)."

    if intent == "SERVICE_HEALTH_CHECK":
        svc_status = str(data.get("status", "unknown")).lower()
        if lang == "vi":
            state_vi = (
                "đang hoạt động ổn định"
                if svc_status in ("ok", "healthy", "up")
                else f"có dấu hiệu bất thường ({svc_status})"
            )
            return f"Đã kiểm tra dịch vụ {service}: dịch vụ {state_vi}."
        return f"Checked {service}: current reported health is {svc_status}."

    if lang == "vi":
        return (
            f"Đã thu thập dữ liệu chẩn đoán cho {service}. "
            "Không phát hiện lỗi thu thập dữ liệu; bạn có thể mở phần chi tiết kỹ thuật bên dưới để xem bằng chứng cụ thể."
        )
    return (
        f"Collected diagnostic telemetry for {service}. "
        "Expand technical details below to inspect the underlying evidence."
    )
