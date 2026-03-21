"""position lifecycle and exit policy

Revision ID: 20260321_0014
Revises: 20260320_0013
Create Date: 2026-03-21 09:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260321_0014"
down_revision = "20260320_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exit_policy_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("legacy_exit_mode", sa.String(length=64), nullable=False),
        sa.Column("timed_exit_hours", sa.Integer(), nullable=True),
        sa.Column("profit_take_pct", sa.Float(), nullable=True),
        sa.Column("stop_loss_pct", sa.Float(), nullable=True),
        sa.Column("max_legacy_positions", sa.Integer(), nullable=False),
        sa.Column("force_close_on_rotation", sa.Boolean(), nullable=False),
        sa.Column("force_close_on_halt", sa.Boolean(), nullable=False),
        sa.Column("force_close_on_market_disable", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_active", "legacy_exit_mode", "created_at", "updated_at"):
        op.create_index(f"ix_exit_policy_configs_{name}", "exit_policy_configs", [name])

    op.create_table(
        "position_lifecycle_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("paper_position_id_ref", sa.Integer(), sa.ForeignKey("paper_positions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lifecycle_state", sa.String(length=32), nullable=False),
        sa.Column("source_trader_id_ref", sa.Integer(), sa.ForeignKey("traders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("selection_state_at_open", sa.String(length=32), nullable=True),
        sa.Column("became_legacy_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("close_policy_reason", sa.Text(), nullable=True),
        sa.Column("managed_by_exit_policy", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("paper_position_id_ref", name="uq_position_lifecycle_position"),
    )
    for name in (
        "paper_position_id_ref",
        "lifecycle_state",
        "source_trader_id_ref",
        "selection_state_at_open",
        "became_legacy_at",
        "managed_by_exit_policy",
        "created_at",
        "updated_at",
    ):
        op.create_index(f"ix_position_lifecycle_states_{name}", "position_lifecycle_states", [name])

    op.create_table(
        "position_exit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("paper_position_id_ref", sa.Integer(), sa.ForeignKey("paper_positions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("paper_position_id_ref", "event_type", "created_at"):
        op.create_index(f"ix_position_exit_events_{name}", "position_exit_events", [name])


def downgrade() -> None:
    for table, indexes in (
        ("position_exit_events", ["paper_position_id_ref", "event_type", "created_at"]),
        (
            "position_lifecycle_states",
            [
                "paper_position_id_ref",
                "lifecycle_state",
                "source_trader_id_ref",
                "selection_state_at_open",
                "became_legacy_at",
                "managed_by_exit_policy",
                "created_at",
                "updated_at",
            ],
        ),
        ("exit_policy_configs", ["name", "is_active", "legacy_exit_mode", "created_at", "updated_at"]),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
