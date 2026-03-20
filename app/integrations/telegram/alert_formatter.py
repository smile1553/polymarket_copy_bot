from __future__ import annotations

from app.services.notification_rules import NotificationEvent


class TelegramAlertFormatter:
    """Formats proactive Telegram alerts in concise, human-readable Traditional Chinese."""

    def format(self, event: NotificationEvent) -> str:
        if event.event_type == "system_health_not_ok":
            return (
                f"{self._icon(event.severity)} 系統狀態不太對\n\n"
                f"{event.message}\n\n"
                "這個先別放著。"
            )
        if event.event_type == "execution_request_rejected":
            request_id = event.context.get("execution_request_id")
            return (
                f"{self._icon(event.severity)} 有一筆 execution 被擋下來了\n\n"
                f"request #{request_id}\n"
                f"{event.message}\n\n"
                "目前沒有真的送出去。"
            )
        if event.event_type == "security_review_critical":
            return (
                f"{self._icon(event.severity)} 安全檢查出現 critical finding\n\n"
                f"{event.message}\n\n"
                "這個別拖，先看。"
            )
        if event.event_type == "connector_health_not_ok":
            venue_name = event.context.get("venue_name")
            return (
                f"{self._icon(event.severity)} connector 健康狀態有問題\n\n"
                f"{venue_name}\n"
                f"{event.message}\n\n"
                "現在先不要把它當正常。"
            )
        if event.event_type == "emergency_stop_active":
            return (
                f"{self._icon(event.severity)} 系統目前是緊急停止\n\n"
                f"{event.message}\n\n"
                "這不是提醒而已，是真的要看。"
            )
        if event.event_type in {"shadow_runner_state_problem", "shadow_runner_event_problem"}:
            return (
                f"{self._icon(event.severity)} shadow runner 有狀況\n\n"
                f"{event.message}\n\n"
                "這個先別放著，至少先看最近一輪 cycle。"
            )
        return (
            f"{self._icon(event.severity)} 有件事你可能要看一下\n\n"
            f"{event.title}\n"
            f"{event.message}"
        )

    def subject(self, event: NotificationEvent) -> str:
        return f"alert:{event.event_type}:{event.dedupe_key}"

    def _icon(self, severity: str) -> str:
        if severity == "critical":
            return "🚨"
        if severity == "warning":
            return "⚠️"
        return "ℹ️"
