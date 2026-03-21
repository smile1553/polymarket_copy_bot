from datetime import UTC, datetime

from app.integrations.telegram.formatter import TelegramFormatter
from app.schemas.self_monitor import RecentActivityItemResponse, VirtualAccountSummaryResponse
from app.services.telegram_monitor_service import (
    TelegramOverviewData,
    TelegramPositionSnapshot,
    TelegramSignalSummary,
)


def test_telegram_formatter_overview_normal_tone():
    formatter = TelegramFormatter()
    text = formatter.format_overview(
        TelegramOverviewData(
            system_health_status="ok",
            control_status="running",
            tracked_traders=3,
            active_markets=2,
            recent_signal_total=3,
            recent_signal_status_counts={"approved": 1, "rejected": 1, "pending": 1},
            open_position_count=1,
            total_realized_pnl=1.2,
            total_unrealized_pnl=2.22,
            recent_execution_issue_count=0,
            latest_readiness_status="pass",
            latest_security_review_status="pass",
            latest_checklist_status="pass",
            latest_replay_status="completed",
            latest_evaluation_status="completed",
            latest_evaluation_type="replay_comparison",
            best_recent_replay_pnl_pct=0.0842,
            latest_config_comparison_hint="candidate 比較穩，但 baseline 的報酬略高。",
            shadow_runner_status="running",
            shadow_runner_last_heartbeat_at=datetime.now(UTC),
            shadow_runner_last_completed_cycle_at=datetime.now(UTC),
            latest_runner_cycle_status="completed",
            active_trader_count=2,
            watchlist_trader_count=1,
            legacy_position_count=1,
            recent_exit_policy_event_count=1,
            recent_forced_close_count=1,
            recent_rotation_event_count=1,
            active_follow_set_changed_recently=True,
            recent_issue_count=0,
            requires_attention=False,
            virtual_account=VirtualAccountSummaryResponse(
                id=1,
                name="default-shadow-account",
                cash_balance=450.0,
                reserved_balance=0.0,
                equity=452.22,
                realized_pnl=1.2,
                unrealized_pnl=2.22,
                max_drawdown_pct=0.05,
                daily_pnl=3.42,
                is_halted=False,
                halt_reason=None,
            ),
            last_updated_at=datetime.now(UTC),
        )
    )
    assert "📍 目前狀態" in text
    assert "目前看起來都正常" in text
    assert "整體看起來還行" in text
    assert "虛擬帳戶權益" in text
    assert "active traders 2 位" in text
    assert "最近 replay：completed" in text
    assert "最近 evaluation：replay_comparison / completed" in text
    assert "設定比較：" in text
    assert "shadow runner：running" in text
    assert "legacy position 還掛著" in text
    assert "force close" in text


def test_telegram_formatter_alerts_handles_empty_and_critical():
    formatter = TelegramFormatter()

    empty = formatter.format_alerts([])
    assert "目前沒有特別需要你處理的事" in empty

    warned = formatter.format_alerts(
        [
            RecentActivityItemResponse(
                source="system",
                event_type="emergency_stop_active",
                severity="critical",
                title="系統現在是緊急停止",
                detail="這不是可以放著不管的狀態。",
                reference_id=1,
                created_at=datetime.now(UTC),
            ),
            RecentActivityItemResponse(
                source="execution",
                event_type="execution_rejected",
                severity="warning",
                title="有執行請求被擋下來",
                detail="剛剛有一筆操作被擋下來了。",
                reference_id=2,
                created_at=datetime.now(UTC),
            ),
        ]
    )
    assert "🔔 最近要注意的事" in warned
    assert "系統現在是緊急停止" in warned
    assert "執行請求被擋下來" in warned

    recent = formatter.format_recent(
        [
            RecentActivityItemResponse(
                source="execution",
                event_type="dry_run_completed",
                severity="info",
                title="有一筆 dry-run 跑完了",
                detail="目前沒有真的送出去。",
                reference_id=3,
                created_at=datetime.now(UTC),
            )
        ]
    )
    assert "🕒 最近動態" in recent
    assert "dry-run 跑完了" in recent


def test_telegram_formatter_positions_and_signals_are_mobile_friendly():
    formatter = TelegramFormatter()

    positions_text = formatter.format_positions(
        [
            TelegramPositionSnapshot(
                id=1,
                market_id_ref=1,
                outcome_id_ref=1,
                side="buy",
                quantity=100.0,
                avg_entry_price=0.4178,
                unrealized_pnl=2.22,
                status="open",
            )
        ]
    )
    assert "📦 目前持倉" in positions_text
    assert "浮動盈虧 +2.22" in positions_text

    signals_text = formatter.format_signals(
        [
            TelegramSignalSummary(
                id=1,
                direction="follow",
                status="approved",
                confidence=0.82,
                generated_at=datetime.now(UTC),
            )
        ]
    )
    assert "📡 最近訊號" in signals_text
    assert "#1" in signals_text
    assert "/signal <id>" in signals_text
