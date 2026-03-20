"""phase2 paper trading

Revision ID: 20260319_0003
Revises: 20260319_0002
Create Date: 2026-03-19 18:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0003"
down_revision = "20260319_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("signal_id_ref", sa.Integer(), nullable=True),
        sa.Column("trader_id_ref", sa.Integer(), nullable=True),
        sa.Column("market_id_ref", sa.Integer(), nullable=True),
        sa.Column("outcome_id_ref", sa.Integer(), nullable=True),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("requested_price", sa.Float(), nullable=True),
        sa.Column("requested_quantity", sa.Float(), nullable=True),
        sa.Column("effective_price", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("execution_mode", sa.String(length=20), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["signal_id_ref"], ["trade_signals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["trader_id_ref"], ["traders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["market_id_ref"], ["markets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["outcome_id_ref"], ["market_outcomes.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_paper_orders_signal_id_ref", "paper_orders", ["signal_id_ref"])
    op.create_index("ix_paper_orders_trader_id_ref", "paper_orders", ["trader_id_ref"])
    op.create_index("ix_paper_orders_market_id_ref", "paper_orders", ["market_id_ref"])
    op.create_index("ix_paper_orders_outcome_id_ref", "paper_orders", ["outcome_id_ref"])
    op.create_index("ix_paper_orders_side", "paper_orders", ["side"])
    op.create_index("ix_paper_orders_status", "paper_orders", ["status"])
    op.create_index("ix_paper_orders_execution_mode", "paper_orders", ["execution_mode"])
    op.create_index("ix_paper_orders_created_at", "paper_orders", ["created_at"])

    op.create_table(
        "paper_fills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("paper_order_id_ref", sa.Integer(), nullable=True),
        sa.Column("fill_price", sa.Float(), nullable=False),
        sa.Column("fill_quantity", sa.Float(), nullable=False),
        sa.Column("fee", sa.Float(), nullable=False),
        sa.Column("fill_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["paper_order_id_ref"], ["paper_orders.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_paper_fills_paper_order_id_ref", "paper_fills", ["paper_order_id_ref"])
    op.create_index("ix_paper_fills_fill_time", "paper_fills", ["fill_time"])

    op.create_table(
        "paper_positions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("market_id_ref", sa.Integer(), nullable=True),
        sa.Column("outcome_id_ref", sa.Integer(), nullable=True),
        sa.Column("side", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("avg_entry_price", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["market_id_ref"], ["markets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["outcome_id_ref"], ["market_outcomes.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_paper_positions_market_id_ref", "paper_positions", ["market_id_ref"])
    op.create_index("ix_paper_positions_outcome_id_ref", "paper_positions", ["outcome_id_ref"])
    op.create_index("ix_paper_positions_side", "paper_positions", ["side"])
    op.create_index("ix_paper_positions_status", "paper_positions", ["status"])
    op.create_index("ix_paper_positions_opened_at", "paper_positions", ["opened_at"])
    op.create_index("ix_paper_positions_updated_at", "paper_positions", ["updated_at"])
    op.create_index(
        "ix_paper_positions_market_outcome_side_status",
        "paper_positions",
        ["market_id_ref", "outcome_id_ref", "side", "status"],
    )

    op.create_table(
        "approval_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("signal_id_ref", sa.Integer(), nullable=True),
        sa.Column("decision_type", sa.String(length=32), nullable=False),
        sa.Column("actor", sa.String(length=255), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["signal_id_ref"], ["trade_signals.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_approval_events_signal_id_ref", "approval_events", ["signal_id_ref"])
    op.create_index("ix_approval_events_decision_type", "approval_events", ["decision_type"])
    op.create_index("ix_approval_events_actor", "approval_events", ["actor"])
    op.create_index("ix_approval_events_created_at", "approval_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_approval_events_created_at", table_name="approval_events")
    op.drop_index("ix_approval_events_actor", table_name="approval_events")
    op.drop_index("ix_approval_events_decision_type", table_name="approval_events")
    op.drop_index("ix_approval_events_signal_id_ref", table_name="approval_events")
    op.drop_table("approval_events")

    op.drop_index("ix_paper_positions_market_outcome_side_status", table_name="paper_positions")
    op.drop_index("ix_paper_positions_updated_at", table_name="paper_positions")
    op.drop_index("ix_paper_positions_opened_at", table_name="paper_positions")
    op.drop_index("ix_paper_positions_status", table_name="paper_positions")
    op.drop_index("ix_paper_positions_side", table_name="paper_positions")
    op.drop_index("ix_paper_positions_outcome_id_ref", table_name="paper_positions")
    op.drop_index("ix_paper_positions_market_id_ref", table_name="paper_positions")
    op.drop_table("paper_positions")

    op.drop_index("ix_paper_fills_fill_time", table_name="paper_fills")
    op.drop_index("ix_paper_fills_paper_order_id_ref", table_name="paper_fills")
    op.drop_table("paper_fills")

    op.drop_index("ix_paper_orders_created_at", table_name="paper_orders")
    op.drop_index("ix_paper_orders_execution_mode", table_name="paper_orders")
    op.drop_index("ix_paper_orders_status", table_name="paper_orders")
    op.drop_index("ix_paper_orders_side", table_name="paper_orders")
    op.drop_index("ix_paper_orders_outcome_id_ref", table_name="paper_orders")
    op.drop_index("ix_paper_orders_market_id_ref", table_name="paper_orders")
    op.drop_index("ix_paper_orders_trader_id_ref", table_name="paper_orders")
    op.drop_index("ix_paper_orders_signal_id_ref", table_name="paper_orders")
    op.drop_table("paper_orders")
