from __future__ import annotations

from datetime import UTC, datetime

from app.schemas.signal import SignalDetailResponse
from app.schemas.paper import PaperPositionResponse
from app.services.telegram_monitor_service import (
    TelegramExecutionSummary,
    TelegramOverviewData,
    TelegramPositionSnapshot,
    TelegramRecentItem,
    TelegramSafetySummary,
    TelegramSignalSummary,
)
from app.schemas.execution import ExecutionRequestDetailResponse


class TelegramFormatter:
    """Human-friendly Traditional Chinese formatter for Telegram monitoring replies."""

    def format_start(self) -> str:
        return (
            "嗨，我會用比較像人的方式幫你看系統。\n\n"
            "下面我先把主選單打開，你點按鈕就好。真的想打字也還是可以。"
        )

    def format_help(self) -> str:
        return (
            "可用指令：\n"
            "/overview 系統總覽\n"
            "/alerts 最近要注意的事\n"
            "/recent 最近動態\n"
            "/positions 目前持倉\n"
            "/signals 最近訊號\n"
            "/signal <id> 看單筆訊號\n"
            "/execution 最近執行請求\n"
            "/execution <id> 看單筆執行\n"
            "/safety 安全與 readiness 摘要"
        )

    def format_unauthorized(self) -> str:
        return "這個 chat 目前沒有查看權限。先別硬試，去確認一下 bot 設定。"

    def format_unknown(self) -> str:
        return "這個指令我看不懂。你可以先打 `/help`，我用簡短版給你看。"

    def format_bad_argument(self, command_name: str) -> str:
        if command_name == "/signal":
            return "這個要帶 signal id，像 `/signal 1`。"
        if command_name == "/execution":
            return "這個要帶 execution id，像 `/execution 3`。"
        return "參數看起來不對，重打一個簡單版本就好。"

    def format_not_found(self, item_type: str, identifier: str) -> str:
        return f"我這邊沒找到 {item_type} #{identifier}。可能 id 不對，或那筆資料現在不存在。"

    def format_overview(self, data: TelegramOverviewData) -> str:
        lines = ["📍 目前狀態", ""]
        lines.append(self._overview_health_line(data))
        lines.append(
            f"最近 24 小時有 {data.recent_signal_total} 筆訊號"
        )
        lines.append(
            f"通過 {data.recent_signal_status_counts.get('approved', 0)}、"
            f"拒絕 {data.recent_signal_status_counts.get('rejected', 0)}、"
            f"paper executed {data.recent_signal_status_counts.get('paper_executed', 0)}、"
            f"還在等 {data.recent_signal_status_counts.get('pending', 0)}"
        )
        lines.append(f"目前 active traders {data.active_trader_count} 位，watchlist {data.watchlist_trader_count} 位")
        if data.legacy_position_count > 0:
            lines.append(f"另外有 {data.legacy_position_count} 筆 legacy position 還掛著。")
        lines.append(
            f"現在有 {data.open_position_count} 筆持倉，"
            f"浮動盈虧 {self._signed(data.total_unrealized_pnl)}，"
            f"已實現 {self._signed(data.total_realized_pnl)}"
        )
        if data.virtual_account is not None:
            lines.append(
                f"虛擬帳戶權益 {self._signed(data.virtual_account.equity)}，可用現金 {self._signed(data.virtual_account.cash_balance)}"
            )
            if data.virtual_account.is_halted:
                lines.append(f"目前 shadow account 已停下來：{data.virtual_account.halt_reason or '原因待確認'}")
        if data.recent_execution_issue_count > 0:
            lines.append(f"另外有 {data.recent_execution_issue_count} 筆執行請求最近卡住了。")
        readiness_text = data.latest_readiness_status or "目前沒看到"
        security_text = data.latest_security_review_status or "目前沒看到"
        lines.append(f"readiness：{readiness_text}；security review：{security_text}")
        if data.latest_replay_status:
            lines.append(f"最近 replay：{data.latest_replay_status}")
        if data.latest_evaluation_status:
            lines.append(f"最近 evaluation：{data.latest_evaluation_type or 'summary'} / {data.latest_evaluation_status}")
        if data.best_recent_replay_pnl_pct is not None:
            lines.append(f"最近 replay 最好的一次報酬大約 {data.best_recent_replay_pnl_pct * 100:+.2f}%")
        if data.latest_config_comparison_hint:
            lines.append(f"設定比較：{data.latest_config_comparison_hint}")
        if data.shadow_runner_status:
            lines.append(f"shadow runner：{data.shadow_runner_status}")
        if data.recent_issue_count > 0:
            lines.append(f"最近值得注意的事有 {data.recent_issue_count} 件。")
        if data.recent_forced_close_count > 0:
            lines.append(f"最近有 {data.recent_forced_close_count} 筆部位被 force close。")
        if data.active_follow_set_changed_recently:
            lines.append("active follow set 最近有變動，建議順手看一下 recent。")
        lines.append("")
        lines.append(self._overview_closing_line(data))
        return "\n".join(lines)

    def format_alerts(self, items: list[TelegramRecentItem]) -> str:
        if not items:
            return "🔔 最近要注意的事\n\n目前沒有特別需要你處理的事。"
        lines = ["🔔 最近要注意的事", ""]
        for item in items[:4]:
            prefix = "•"
            if item.severity == "critical":
                prefix = "‼"
            elif item.severity == "warning":
                prefix = "!"
            lines.append(f"{prefix} {item.title}")
            lines.append(f"  {item.detail}")
        return "\n".join(lines)

    def format_recent(self, items: list[TelegramRecentItem]) -> str:
        if not items:
            return "🕒 最近動態\n\n最近沒有什麼值得特別翻的紀錄。"
        lines = ["🕒 最近動態", ""]
        for item in items[:5]:
            prefix = "•"
            if item.severity == "critical":
                prefix = "‼"
            elif item.severity == "warning":
                prefix = "!"
            lines.append(f"{prefix} {item.title}")
            lines.append(f"  {item.detail}")
        return "\n".join(lines)

    def format_positions(self, positions: list[TelegramPositionSnapshot]) -> str:
        if not positions:
            return "📦 目前持倉\n\n現在沒有還開著的部位，畫面算乾淨。"
        lines = ["📦 目前持倉", "", f"現在有 {len(positions)} 筆還開著"]
        for item in positions[:3]:
            lines.append(
                f"- 市場 #{item.market_id_ref} / outcome #{item.outcome_id_ref}｜{item.side}｜數量 {self._trim(item.quantity)}"
            )
            lines.append(
                f"  均價 {self._trim(item.avg_entry_price)}，浮動盈虧 {self._signed(item.unrealized_pnl)}"
            )
        if any(item.unrealized_pnl < 0 for item in positions):
            lines.append("")
            lines.append("有幾筆不是很好看，但還沒到失控。")
        else:
            lines.append("")
            lines.append("目前這些部位都還算站得住。")
        return "\n".join(lines)

    def format_position_detail(self, position: PaperPositionResponse) -> str:
        lines = [f"📦 Position #{position.id}", ""]
        lines.append(f"市場 #{position.market_id_ref} / outcome #{position.outcome_id_ref}")
        lines.append(f"方向：{position.side}")
        lines.append(f"數量：{self._trim(position.quantity)}")
        lines.append(f"均價：{self._trim(position.avg_entry_price)}")
        lines.append(f"已實現：{self._signed(position.realized_pnl)}")
        lines.append(f"浮動盈虧：{self._signed(position.unrealized_pnl)}")
        lines.append("")
        if position.status == "open":
            lines.append("這筆還開著，目前就是先盯盈虧跟方向有沒有走偏。")
        else:
            lines.append("這筆已經收掉了，現在比較像回頭看紀錄。")
        return "\n".join(lines)

    def format_signals(self, signals: list[TelegramSignalSummary]) -> str:
        if not signals:
            return "📡 最近訊號\n\n目前沒有可看的新訊號。"
        lines = ["📡 最近訊號", ""]
        for item in signals[:5]:
            lines.append(
                f"- #{item.id}｜{item.status}｜{item.direction}｜信心 {round(item.confidence * 100)}%"
            )
        lines.append("")
        lines.append("想看單筆細節的話，直接打 `/signal <id>`。")
        return "\n".join(lines)

    def format_signal_detail(self, signal: SignalDetailResponse) -> str:
        lines = [f"📡 Signal #{signal.id}", ""]
        lines.append(self._signal_status_line(signal))
        if signal.related_simulations:
            lines.append(f"有 {len(signal.related_simulations)} 筆 simulation 可參考。")
        else:
            lines.append("這筆目前沒有 simulation 結果。")
        if signal.related_paper_orders:
            lines.append(f"它有直接走到 paper execution，已經留下 {len(signal.related_paper_orders)} 筆 paper order。")
        elif signal.workflow_status == "approved":
            lines.append("這筆已經通過審核，但還沒真的變成 paper execution。")
        else:
            lines.append("這筆還沒走到直接的 paper execution。")
        if signal.direct_paper_positions:
            lines.append(f"目前看得到 {len(signal.direct_paper_positions)} 筆直接對應的持倉。")
        elif signal.related_market_positions:
            lines.append(f"有 {len(signal.related_market_positions)} 筆同市場脈絡持倉，但不是它直接帶出的。")
        if signal.related_venue_orders:
            status_text = self._status_count_line(signal.venue_order_status_counts)
            lines.append(f"venue stub 有動過，狀態分布：{status_text}")
        else:
            lines.append("目前沒有 venue stub 活動。")
        lines.append("")
        lines.append(self._signal_closing_line(signal))
        return "\n".join(lines)

    def format_execution_summary(self, requests: list[TelegramExecutionSummary]) -> str:
        if not requests:
            return "🧭 最近執行請求\n\n目前沒有新的 execution request。"
        lines = ["🧭 最近執行請求", ""]
        for item in requests[:5]:
            extra = f"｜原因：{item.failure_reason}" if item.failure_reason and item.status in {"rejected", "failed"} else ""
            lines.append(
                f"- #{item.id}｜{item.execution_mode}｜{item.requested_action}｜{item.status}{extra}"
            )
        return "\n".join(lines)

    def format_execution_detail(self, request: ExecutionRequestDetailResponse) -> str:
        lines = [f"🧭 Execution #{request.id}", ""]
        lines.append(
            f"這筆想做的是 `{request.requested_action}`，模式是 `{request.execution_mode}`。"
        )
        if request.status in {"validated", "dry_run_completed", "stub_submitted"}:
            lines.append("前置檢查有過。")
        elif request.status in {"rejected", "failed"}:
            lines.append("這筆被擋下來了。")
        else:
            lines.append("這筆還在流程中，還沒走完。")
        if request.failure_reason:
            lines.append(f"原因：{request.failure_reason}")
        if request.execution_mode == "dry_run":
            lines.append("它只停在 dry-run，沒有碰任何外部下單。")
        if request.execution_mode == "connector_stub":
            lines.append("它只有走到 stub connector，不是真的對外送單。")
        if request.venue_orders:
            latest = request.venue_orders[-1].status
            lines.append(f"最新 venue order 狀態是 `{latest}`。")
        lines.append("")
        lines.append(self._execution_closing_line(request))
        return "\n".join(lines)

    def format_safety(self, data: TelegramSafetySummary) -> str:
        lines = ["🛡️ 安全摘要", ""]
        lines.append(f"readiness：{data.readiness_status or '還沒看到報告'}")
        lines.append(f"checklist：{data.checklist_status or '還沒看到結果'}")
        lines.append(f"security review：{data.security_review_status or '還沒看到報告'}")
        lines.append(f"threat model：critical {data.threat_critical_count} / high {data.threat_high_count}")
        if data.emergency_stop_active:
            lines.append("目前系統在 emergency stop。這個別放著不管。")
        elif data.security_review_status in {"warning", "fail"} or data.readiness_status in {"warning", "fail"}:
            lines.append("大的問題不是沒有，但現在重點是把 warning / fail 那些先處理掉。")
        else:
            lines.append("整體安全姿態還算穩，至少目前沒有看到要立刻衝去救火的事。")
        if data.future_live_profiles > 0:
            lines.append("另外有 future_live 規劃資料，但它現在仍然只是規劃，不可執行。")
        return "\n".join(lines)

    def _overview_health_line(self, data: TelegramOverviewData) -> str:
        if data.control_status == "emergency_stopped":
            return "系統目前在緊急停止狀態。"
        if data.system_health_status == "failed":
            return "系統現在有明顯故障，先別把它當正常。"
        if data.system_health_status == "degraded" or data.recent_execution_issue_count > 0:
            return "系統大致還在跑，但有些地方不太順。"
        return "目前看起來都正常。"

    def _overview_closing_line(self, data: TelegramOverviewData) -> str:
        if data.virtual_account is not None and data.virtual_account.is_halted:
            return "shadow account 現在是停住的，這個先別當小事。"
        if data.requires_attention:
            return "現在不是爆炸，但有幾件事值得你看一下。"
        if data.control_status == "emergency_stopped":
            return "先處理 emergency stop 的原因，再看別的。"
        if data.latest_security_review_status in {"warning", "fail"} or data.latest_readiness_status in {"warning", "fail"}:
            return "大的問題沒看到，但也不是完全沒事。"
        if data.recent_execution_issue_count > 0:
            return "整體還行，不過有幾筆 execution 要回頭看一下。"
        return "整體看起來還行，沒有明顯爆炸。"

    def _signal_status_line(self, signal: SignalDetailResponse) -> str:
        mapping = {
            "pending": "這筆還在等處理。",
            "approved": "這筆已經通過審核。",
            "rejected": "這筆已經被拒絕了。",
            "paper_executed": "這筆已經走到 paper execution。",
            "expired": "這筆已經過期了。",
        }
        return mapping.get(signal.workflow_status, f"這筆目前狀態是 {signal.workflow_status}。")

    def _signal_closing_line(self, signal: SignalDetailResponse) -> str:
        if signal.workflow_status == "rejected":
            return "這筆就先當作收掉，不用再期待它往下走。"
        if signal.related_paper_orders:
            return "這筆不只看過，還真的在 paper 層留下痕跡了。"
        if signal.workflow_status == "approved":
            return "它已經過審，但還沒真的進場。"
        if signal.related_market_positions and not signal.direct_paper_positions:
            return "市場裡有它的脈絡，但那不代表這筆自己真的帶出部位。"
        return "目前它比較像在觀察期，還沒有更深的後續。"

    def _execution_closing_line(self, request: ExecutionRequestDetailResponse) -> str:
        if request.status in {"rejected", "failed"}:
            return "這筆先不要幻想它成功，它就是被擋住了。"
        if request.execution_mode == "dry_run":
            return "這筆只是演練，沒有真的碰外部系統。"
        if request.execution_mode == "connector_stub":
            return "這筆只有走 stub 流程，還在安全邊界裡。"
        return "目前看起來還在非 live 的安全範圍內。"

    def _status_count_line(self, counts: dict[str, int]) -> str:
        ordered = []
        for name in ("accepted", "working", "filled", "cancelled", "rejected", "expired"):
            if counts.get(name):
                ordered.append(f"{name} {counts[name]}")
        return "、".join(ordered) if ordered else "目前沒有明顯動作"

    def _signed(self, value: float) -> str:
        return f"{value:+.2f}"

    def _trim(self, value: float) -> str:
        return f"{value:.4f}".rstrip("0").rstrip(".")
