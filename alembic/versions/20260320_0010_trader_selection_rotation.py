"""trader selection rotation

Revision ID: 20260320_0010
Revises: 20260320_0009
Create Date: 2026-03-20 03:20:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0010"
down_revision = "20260320_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trader_selection_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("min_score_to_follow", sa.Float(), nullable=False),
        sa.Column("min_recent_trades", sa.Integer(), nullable=False),
        sa.Column("min_win_rate_7d", sa.Float(), nullable=False),
        sa.Column("min_roi_7d", sa.Float(), nullable=False),
        sa.Column("max_drawdown_threshold", sa.Float(), nullable=False),
        sa.Column("max_allowed_staleness_hours", sa.Integer(), nullable=False),
        sa.Column("max_active_traders", sa.Integer(), nullable=False),
        sa.Column("rotation_cooldown_hours", sa.Integer(), nullable=False),
        sa.Column("prefer_shadow_performance", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    for name in ("name", "is_active", "created_at", "updated_at"):
        op.create_index(f"ix_trader_selection_profiles_{name}", "trader_selection_profiles", [name])

    op.create_table(
        "trader_selection_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trader_id_ref", sa.Integer(), sa.ForeignKey("traders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id_ref", sa.Integer(), sa.ForeignKey("trader_selection_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("score_components_json", sa.Text(), nullable=True),
        sa.Column("selection_reason", sa.Text(), nullable=True),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_state_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("trader_id_ref", "profile_id_ref", name="uq_selection_state_trader_profile"),
    )
    for name in (
        "trader_id_ref",
        "profile_id_ref",
        "state",
        "score",
        "last_evaluated_at",
        "last_state_changed_at",
        "cooldown_until",
        "created_at",
        "updated_at",
    ):
        op.create_index(f"ix_trader_selection_states_{name}", "trader_selection_states", [name])

    op.create_table(
        "trader_rotation_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trader_id_ref", sa.Integer(), sa.ForeignKey("traders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id_ref", sa.Integer(), sa.ForeignKey("trader_selection_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_state", sa.String(length=32), nullable=True),
        sa.Column("new_state", sa.String(length=32), nullable=False),
        sa.Column("trigger_type", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("trader_id_ref", "profile_id_ref", "previous_state", "new_state", "trigger_type", "created_at"):
        op.create_index(f"ix_trader_rotation_events_{name}", "trader_rotation_events", [name])


def downgrade() -> None:
    for table, indexes in (
        ("trader_rotation_events", ["trader_id_ref", "profile_id_ref", "previous_state", "new_state", "trigger_type", "created_at"]),
        (
            "trader_selection_states",
            ["trader_id_ref", "profile_id_ref", "state", "score", "last_evaluated_at", "last_state_changed_at", "cooldown_until", "created_at", "updated_at"],
        ),
        ("trader_selection_profiles", ["name", "is_active", "created_at", "updated_at"]),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
