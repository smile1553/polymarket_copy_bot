from enum import StrEnum


class ControlStatus(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    EMERGENCY_STOPPED = "emergency_stopped"


class HealthStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"


class NotificationChannel(StrEnum):
    TELEGRAM = "telegram"
    DISCORD = "discord"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"


class RiskSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class SignalDirection(StrEnum):
    FOLLOW = "follow"
    WATCH = "watch"
    IGNORE = "ignore"


class SimulationTradeStatus(StrEnum):
    PENDING = "pending"
    ENTERED = "entered"
    EXITED = "exited"
    EXPIRED = "expired"
    INVALID = "invalid"


class SimulationMode(StrEnum):
    FIXED_LATENCY = "fixed_latency"
    CONFIGURABLE = "configurable"
    REPLAY = "replay"


class SimulationRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DecisionType(StrEnum):
    AUTO = "auto"
    MANUAL_APPROVED = "manual_approved"
    MANUAL_REJECTED = "manual_rejected"
    SKIPPED = "skipped"


class SignalWorkflowStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    PAPER_EXECUTED = "paper_executed"
    EXPIRED = "expired"


class PaperOrderStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    PLACED = "placed"
    FILLED = "filled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FAILED = "failed"


class ExecutionMode(StrEnum):
    PAPER = "paper"


class PaperPositionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class ApprovalDecisionType(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    AUTO_SKIPPED = "auto_skipped"


class AttributionType(StrEnum):
    TRADER = "trader"
    MARKET = "market"
    CATEGORY = "category"
    SIGNAL_RULE = "signal_rule"


class BoundaryExecutionMode(StrEnum):
    DRY_RUN = "dry_run"
    CONNECTOR_STUB = "connector_stub"


class ExecutionRequestedAction(StrEnum):
    PLACE_ORDER = "place_order"
    CANCEL_ORDER = "cancel_order"
    CLOSE_POSITION = "close_position"


class ExecutionRequestStatus(StrEnum):
    PENDING = "pending"
    VALIDATED = "validated"
    REJECTED = "rejected"
    DRY_RUN_COMPLETED = "dry_run_completed"
    STUB_SUBMITTED = "stub_submitted"
    FAILED = "failed"


class AuditEventLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class SignerProfileMode(StrEnum):
    DISABLED = "disabled"
    MOCK = "mock"
    FUTURE_EXTERNAL = "future_external"


class VenueName(StrEnum):
    POLYMARKET_STUB = "polymarket_stub"


class VenueOrderActionType(StrEnum):
    PLACE = "place"
    CANCEL = "cancel"
    CLOSE = "close"


class VenueOrderStatus(StrEnum):
    ACCEPTED = "accepted"
    WORKING = "working"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ConnectorProfileMode(StrEnum):
    STUB = "stub"
    DISABLED = "disabled"
    FUTURE_LIVE = "future_live"


class ReadinessStatus(StrEnum):
    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


class ThreatCategory(StrEnum):
    CREDENTIAL = "credential"
    EXECUTION = "execution"
    CONFIG = "config"
    API = "api"
    DEPLOYMENT = "deployment"
    MONITORING = "monitoring"
    DATA_INTEGRITY = "data_integrity"
    CONNECTOR = "connector"
    HUMAN_ERROR = "human_error"


class ImpactLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class LikelihoodLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class MitigationStatus(StrEnum):
    PLANNED = "planned"
    PARTIAL = "partial"
    IMPLEMENTED = "implemented"
    ACCEPTED_RISK = "accepted_risk"


class DeploymentChecklistType(StrEnum):
    PRE_DEPLOY = "pre_deploy"
    PRE_ENABLE = "pre_enable"
    SECURITY_REVIEW = "security_review"
    INCIDENT_READINESS = "incident_readiness"


class ChecklistStatus(StrEnum):
    DRAFT = "draft"
    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


class RunbookType(StrEnum):
    INCIDENT_RESPONSE = "incident_response"
    ROLLBACK = "rollback"
    EMERGENCY_STOP = "emergency_stop"
    CONFIG_CHANGE = "config_change"
    CONNECTOR_REVIEW = "connector_review"


class VirtualLedgerEntryType(StrEnum):
    DEPOSIT = "deposit"
    RESERVE = "reserve"
    RELEASE = "release"
    FILL = "fill"
    FEE = "fee"
    PNL_MARK = "pnl_mark"
    HALT = "halt"
    RESET = "reset"


class CopyTradeSizingMode(StrEnum):
    FIXED_AMOUNT = "fixed_amount"
    PORTFOLIO_PCT = "portfolio_pct"
    SOURCE_POSITION_PCT = "source_position_pct"
    CAPPED_HYBRID = "capped_hybrid"


class TraderSelectionStateType(StrEnum):
    ACTIVE = "active"
    WATCHLIST = "watchlist"
    DISABLED = "disabled"
    IGNORED = "ignored"


class TraderRotationTriggerType(StrEnum):
    SCORE_UPGRADE = "score_upgrade"
    SCORE_DROP = "score_drop"
    STALE = "stale"
    DRAWDOWN = "drawdown"
    SHADOW_UNDERPERFORMANCE = "shadow_underperformance"
    MANUAL_SEED = "manual_seed"


class ReplayRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    HALTED = "halted"


class ShadowRunnerStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    HALTED = "halted"


class ShadowRunnerCycleStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class EvaluationReportType(StrEnum):
    REPLAY_COMPARISON = "replay_comparison"
    SHADOW_PERIOD_SUMMARY = "shadow_period_summary"
    CONFIG_COMPARISON = "config_comparison"
    STRATEGY_SNAPSHOT = "strategy_snapshot"


class EvaluationReportStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class LegacyExitMode(StrEnum):
    HOLD_UNTIL_RESOLUTION = "hold_until_resolution"
    IMMEDIATE_SHADOW_CLOSE = "immediate_shadow_close"
    TIMED_EXIT = "timed_exit"
    PNL_THRESHOLD = "pnl_threshold"
    RISK_FORCED = "risk_forced"


class PositionLifecycleStateType(StrEnum):
    ACTIVE_FOLLOW = "active_follow"
    LEGACY = "legacy"
    CLOSING = "closing"
    CLOSED = "closed"
    FORCED_CLOSED = "forced_closed"


class PositionExitEventType(StrEnum):
    MARKED_LEGACY = "marked_legacy"
    CLOSE_TRIGGERED = "close_triggered"
    SHADOW_CLOSED = "shadow_closed"
    RESOLVED = "resolved"
    FORCED_CLOSE_SKIPPED = "forced_close_skipped"
