"""shadow mode foundation

Revision ID: 20260320_0009
Revises: 20260320_0008
Create Date: 2026-03-20 02:05:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0009"
down_revision = "20260320_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "external_sync_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_key", sa.String(length=255), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cursor_json", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_external_sync_state_source_name", "external_sync_state", ["source_name"])
    op.create_index("ix_external_sync_state_entity_type", "external_sync_state", ["entity_type"])
    op.create_index("ix_external_sync_state_entity_key", "external_sync_state", ["entity_key"])
    op.create_index("ix_external_sync_state_last_synced_at", "external_sync_state", ["last_synced_at"])
    op.create_index("ix_external_sync_state_updated_at", "external_sync_state", ["updated_at"])

    op.create_table(
        "virtual_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("base_currency", sa.String(length=16), nullable=False),
        sa.Column("starting_capital", sa.Float(), nullable=False),
        sa.Column("cash_balance", sa.Float(), nullable=False),
        sa.Column("reserved_balance", sa.Float(), nullable=False),
        sa.Column("equity", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("max_drawdown_pct", sa.Float(), nullable=False),
        sa.Column("daily_pnl", sa.Float(), nullable=False),
        sa.Column("is_halted", sa.Boolean(), nullable=False),
        sa.Column("halt_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_halted", "created_at", "updated_at"):
        op.create_index(f"ix_virtual_accounts_{name}", "virtual_accounts", [name])

    op.create_table(
        "virtual_account_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("virtual_account_id_ref", sa.Integer(), sa.ForeignKey("virtual_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cash_balance", sa.Float(), nullable=False),
        sa.Column("reserved_balance", sa.Float(), nullable=False),
        sa.Column("equity", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("drawdown_pct", sa.Float(), nullable=False),
        sa.Column("daily_pnl", sa.Float(), nullable=False),
        sa.Column("open_positions_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("virtual_account_id_ref", "snapshot_time", "created_at"):
        op.create_index(f"ix_virtual_account_snapshots_{name}", "virtual_account_snapshots", [name])

    op.create_table(
        "virtual_ledger_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("virtual_account_id_ref", sa.Integer(), sa.ForeignKey("virtual_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entry_type", sa.String(length=32), nullable=False),
        sa.Column("reference_type", sa.String(length=64), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("balance_after", sa.Float(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("virtual_account_id_ref", "entry_type", "reference_type", "reference_id", "created_at"):
        op.create_index(f"ix_virtual_ledger_entries_{name}", "virtual_ledger_entries", [name])

    op.create_table(
        "portfolio_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("starting_capital", sa.Float(), nullable=False),
        sa.Column("max_total_exposure", sa.Float(), nullable=False),
        sa.Column("max_open_positions", sa.Integer(), nullable=False),
        sa.Column("max_exposure_per_market", sa.Float(), nullable=False),
        sa.Column("max_exposure_per_trader", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_active", "created_at", "updated_at"):
        op.create_index(f"ix_portfolio_configs_{name}", "portfolio_configs", [name])

    op.create_table(
        "risk_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("daily_loss_limit", sa.Float(), nullable=False),
        sa.Column("max_drawdown_limit", sa.Float(), nullable=False),
        sa.Column("max_consecutive_losses", sa.Integer(), nullable=False),
        sa.Column("halt_on_security_warning", sa.Boolean(), nullable=False),
        sa.Column("halt_on_readiness_fail", sa.Boolean(), nullable=False),
        sa.Column("halt_on_connector_health_fail", sa.Boolean(), nullable=False),
        sa.Column("auto_stop_on_limit_breach", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_active", "created_at", "updated_at"):
        op.create_index(f"ix_risk_configs_{name}", "risk_configs", [name])

    op.create_table(
        "copytrade_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("sizing_mode", sa.String(length=32), nullable=False),
        sa.Column("fixed_order_amount", sa.Float(), nullable=True),
        sa.Column("portfolio_pct_per_trade", sa.Float(), nullable=True),
        sa.Column("source_position_pct", sa.Float(), nullable=True),
        sa.Column("max_order_amount", sa.Float(), nullable=True),
        sa.Column("min_order_amount", sa.Float(), nullable=True),
        sa.Column("slippage_buffer_pct", sa.Float(), nullable=False),
        sa.Column("follow_delay_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_active", "sizing_mode", "created_at", "updated_at"):
        op.create_index(f"ix_copytrade_configs_{name}", "copytrade_configs", [name])

    op.create_table(
        "trader_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trader_id_ref", sa.Integer(), sa.ForeignKey("traders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("sizing_multiplier", sa.Float(), nullable=False),
        sa.Column("max_order_amount_override", sa.Float(), nullable=True),
        sa.Column("disable_following", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("trader_id_ref", "is_enabled", "created_at", "updated_at"):
        op.create_index(f"ix_trader_overrides_{name}", "trader_overrides", [name])

    op.create_table(
        "market_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("market_id_ref", sa.Integer(), sa.ForeignKey("markets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("disable_following", sa.Boolean(), nullable=False),
        sa.Column("max_order_amount_override", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("market_id_ref", "is_enabled", "created_at", "updated_at"):
        op.create_index(f"ix_market_overrides_{name}", "market_overrides", [name])


def downgrade() -> None:
    for table, indexes in (
        ("market_overrides", ["market_id_ref", "is_enabled", "created_at", "updated_at"]),
        ("trader_overrides", ["trader_id_ref", "is_enabled", "created_at", "updated_at"]),
        ("copytrade_configs", ["name", "is_active", "sizing_mode", "created_at", "updated_at"]),
        ("risk_configs", ["name", "is_active", "created_at", "updated_at"]),
        ("portfolio_configs", ["name", "is_active", "created_at", "updated_at"]),
        ("virtual_ledger_entries", ["virtual_account_id_ref", "entry_type", "reference_type", "reference_id", "created_at"]),
        ("virtual_account_snapshots", ["virtual_account_id_ref", "snapshot_time", "created_at"]),
        ("virtual_accounts", ["name", "is_halted", "created_at", "updated_at"]),
        ("external_sync_state", ["source_name", "entity_type", "entity_key", "last_synced_at", "updated_at"]),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
