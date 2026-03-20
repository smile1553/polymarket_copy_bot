"""phase25 portfolio diagnostics

Revision ID: 20260319_0004
Revises: 20260319_0003
Create Date: 2026-03-19 21:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0004"
down_revision = "20260319_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portfolio_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_realized_pnl", sa.Float(), nullable=False),
        sa.Column("total_unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("total_exposure", sa.Float(), nullable=False),
        sa.Column("open_position_count", sa.Integer(), nullable=False),
        sa.Column("closed_position_count", sa.Integer(), nullable=False),
        sa.Column("win_rate", sa.Float(), nullable=False),
        sa.Column("avg_return_pct", sa.Float(), nullable=False),
        sa.Column("max_drawdown", sa.Float(), nullable=False),
        sa.Column("sharpe_like_ratio", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_portfolio_snapshots_snapshot_time", "portfolio_snapshots", ["snapshot_time"])
    op.create_index("ix_portfolio_snapshots_created_at", "portfolio_snapshots", ["created_at"])

    op.create_table(
        "strategy_diagnostics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("diagnostic_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trader_id_ref", sa.Integer(), nullable=True),
        sa.Column("market_id_ref", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("metric_name", sa.String(length=100), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("metric_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["trader_id_ref"], ["traders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["market_id_ref"], ["markets.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_strategy_diagnostics_diagnostic_time", "strategy_diagnostics", ["diagnostic_time"])
    op.create_index("ix_strategy_diagnostics_trader_id_ref", "strategy_diagnostics", ["trader_id_ref"])
    op.create_index("ix_strategy_diagnostics_market_id_ref", "strategy_diagnostics", ["market_id_ref"])
    op.create_index("ix_strategy_diagnostics_category", "strategy_diagnostics", ["category"])
    op.create_index("ix_strategy_diagnostics_metric_name", "strategy_diagnostics", ["metric_name"])
    op.create_index("ix_strategy_diagnostics_created_at", "strategy_diagnostics", ["created_at"])

    op.create_table(
        "performance_attributions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("attribution_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attribution_type", sa.String(length=32), nullable=False),
        sa.Column("reference_id", sa.String(length=100), nullable=False),
        sa.Column("pnl_contribution", sa.Float(), nullable=False),
        sa.Column("trade_count", sa.Integer(), nullable=False),
        sa.Column("win_rate", sa.Float(), nullable=False),
        sa.Column("avg_return_pct", sa.Float(), nullable=False),
        sa.Column("metric_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_performance_attributions_attribution_time", "performance_attributions", ["attribution_time"])
    op.create_index("ix_performance_attributions_attribution_type", "performance_attributions", ["attribution_type"])
    op.create_index("ix_performance_attributions_reference_id", "performance_attributions", ["reference_id"])
    op.create_index("ix_performance_attributions_created_at", "performance_attributions", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_performance_attributions_created_at", table_name="performance_attributions")
    op.drop_index("ix_performance_attributions_reference_id", table_name="performance_attributions")
    op.drop_index("ix_performance_attributions_attribution_type", table_name="performance_attributions")
    op.drop_index("ix_performance_attributions_attribution_time", table_name="performance_attributions")
    op.drop_table("performance_attributions")

    op.drop_index("ix_strategy_diagnostics_created_at", table_name="strategy_diagnostics")
    op.drop_index("ix_strategy_diagnostics_metric_name", table_name="strategy_diagnostics")
    op.drop_index("ix_strategy_diagnostics_category", table_name="strategy_diagnostics")
    op.drop_index("ix_strategy_diagnostics_market_id_ref", table_name="strategy_diagnostics")
    op.drop_index("ix_strategy_diagnostics_trader_id_ref", table_name="strategy_diagnostics")
    op.drop_index("ix_strategy_diagnostics_diagnostic_time", table_name="strategy_diagnostics")
    op.drop_table("strategy_diagnostics")

    op.drop_index("ix_portfolio_snapshots_created_at", table_name="portfolio_snapshots")
    op.drop_index("ix_portfolio_snapshots_snapshot_time", table_name="portfolio_snapshots")
    op.drop_table("portfolio_snapshots")
