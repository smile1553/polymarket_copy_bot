"""phase15 simulation engine

Revision ID: 20260319_0002
Revises: 20260319_0001
Create Date: 2026-03-19 12:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0002"
down_revision = "20260319_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trade_signals", recreate="always") as batch_op:
        batch_op.add_column(sa.Column("source_trade_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("source_trade_time", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("signal_generated_time", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delay_ms", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_trade_signals_source_trade_id_trader_trades",
            "trader_trades",
            ["source_trade_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_trade_signals_source_trade_id", ["source_trade_id"])
        batch_op.create_index("ix_trade_signals_source_trade_time", ["source_trade_time"])
        batch_op.create_index("ix_trade_signals_signal_generated_time", ["signal_generated_time"])

    op.add_column(
        "trader_snapshots",
        sa.Column("roi_7d", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trader_snapshots",
        sa.Column("roi_30d", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trader_snapshots",
        sa.Column("win_rate_7d", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trader_snapshots",
        sa.Column("win_rate_30d", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trader_snapshots",
        sa.Column("recent_trade_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trader_snapshots",
        sa.Column("score_decay_factor", sa.Float(), nullable=False, server_default="1"),
    )
    op.add_column("trader_snapshots", sa.Column("last_trade_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("fixed_latency_ms", sa.Integer(), nullable=True),
        sa.Column("default_slippage_bps", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_simulation_runs_name", "simulation_runs", ["name"])
    op.create_index("ix_simulation_runs_mode", "simulation_runs", ["mode"])
    op.create_index("ix_simulation_runs_enabled", "simulation_runs", ["enabled"])
    op.create_index("ix_simulation_runs_started_at", "simulation_runs", ["started_at"])
    op.create_index("ix_simulation_runs_status", "simulation_runs", ["status"])

    op.create_table(
        "simulated_trades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("simulation_run_id", sa.Integer(), nullable=True),
        sa.Column("signal_id_ref", sa.Integer(), nullable=True),
        sa.Column("trader_id_ref", sa.Integer(), nullable=True),
        sa.Column("market_id_ref", sa.Integer(), nullable=True),
        sa.Column("outcome_id_ref", sa.Integer(), nullable=True),
        sa.Column("source_trade_id_ref", sa.Integer(), nullable=True),
        sa.Column("source_trade_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signal_generated_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("simulated_entry_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("entry_price", sa.Float(), nullable=True),
        sa.Column("source_price", sa.Float(), nullable=True),
        sa.Column("estimated_slippage_pct", sa.Float(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=True),
        sa.Column("side", sa.String(length=20), nullable=True),
        sa.Column("exit_price", sa.Float(), nullable=True),
        sa.Column("pnl", sa.Float(), nullable=True),
        sa.Column("pnl_pct", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("simulation_mode", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["simulation_run_id"], ["simulation_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["signal_id_ref"], ["trade_signals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["trader_id_ref"], ["traders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["market_id_ref"], ["markets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["outcome_id_ref"], ["market_outcomes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_trade_id_ref"], ["trader_trades.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_simulated_trades_simulation_run_id", "simulated_trades", ["simulation_run_id"])
    op.create_index("ix_simulated_trades_signal_id_ref", "simulated_trades", ["signal_id_ref"])
    op.create_index("ix_simulated_trades_trader_id_ref", "simulated_trades", ["trader_id_ref"])
    op.create_index("ix_simulated_trades_market_id_ref", "simulated_trades", ["market_id_ref"])
    op.create_index("ix_simulated_trades_outcome_id_ref", "simulated_trades", ["outcome_id_ref"])
    op.create_index("ix_simulated_trades_source_trade_id_ref", "simulated_trades", ["source_trade_id_ref"])
    op.create_index("ix_simulated_trades_source_trade_time", "simulated_trades", ["source_trade_time"])
    op.create_index("ix_simulated_trades_simulated_entry_time", "simulated_trades", ["simulated_entry_time"])
    op.create_index("ix_simulated_trades_status", "simulated_trades", ["status"])
    op.create_index("ix_simulated_trades_simulation_mode", "simulated_trades", ["simulation_mode"])

    op.create_table(
        "signal_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("signal_id_ref", sa.Integer(), nullable=True),
        sa.Column("decision_type", sa.String(length=32), nullable=False),
        sa.Column("decided_by", sa.String(length=255), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["signal_id_ref"], ["trade_signals.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_signal_decisions_signal_id_ref", "signal_decisions", ["signal_id_ref"])
    op.create_index("ix_signal_decisions_decision_type", "signal_decisions", ["decision_type"])
    op.create_index("ix_signal_decisions_decided_by", "signal_decisions", ["decided_by"])
    op.create_index("ix_signal_decisions_decided_at", "signal_decisions", ["decided_at"])


def downgrade() -> None:
    op.drop_index("ix_signal_decisions_decided_at", table_name="signal_decisions")
    op.drop_index("ix_signal_decisions_decided_by", table_name="signal_decisions")
    op.drop_index("ix_signal_decisions_decision_type", table_name="signal_decisions")
    op.drop_index("ix_signal_decisions_signal_id_ref", table_name="signal_decisions")
    op.drop_table("signal_decisions")

    op.drop_index("ix_simulated_trades_simulation_mode", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_status", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_simulated_entry_time", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_source_trade_time", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_source_trade_id_ref", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_outcome_id_ref", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_market_id_ref", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_trader_id_ref", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_signal_id_ref", table_name="simulated_trades")
    op.drop_index("ix_simulated_trades_simulation_run_id", table_name="simulated_trades")
    op.drop_table("simulated_trades")

    op.drop_index("ix_simulation_runs_status", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_started_at", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_enabled", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_mode", table_name="simulation_runs")
    op.drop_index("ix_simulation_runs_name", table_name="simulation_runs")
    op.drop_table("simulation_runs")

    op.drop_column("trader_snapshots", "last_trade_at")
    op.drop_column("trader_snapshots", "score_decay_factor")
    op.drop_column("trader_snapshots", "recent_trade_count")
    op.drop_column("trader_snapshots", "win_rate_30d")
    op.drop_column("trader_snapshots", "win_rate_7d")
    op.drop_column("trader_snapshots", "roi_30d")
    op.drop_column("trader_snapshots", "roi_7d")

    with op.batch_alter_table("trade_signals", recreate="always") as batch_op:
        batch_op.drop_index("ix_trade_signals_signal_generated_time")
        batch_op.drop_index("ix_trade_signals_source_trade_time")
        batch_op.drop_index("ix_trade_signals_source_trade_id")
        batch_op.drop_constraint("fk_trade_signals_source_trade_id_trader_trades", type_="foreignkey")
        batch_op.drop_column("delay_ms")
        batch_op.drop_column("signal_generated_time")
        batch_op.drop_column("source_trade_time")
        batch_op.drop_column("source_trade_id")
