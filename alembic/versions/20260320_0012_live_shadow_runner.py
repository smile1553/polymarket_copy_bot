"""live shadow runner

Revision ID: 20260320_0012
Revises: 20260320_0011
Create Date: 2026-03-20 06:25:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0012"
down_revision = "20260320_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shadow_runner_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("runner_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_completed_cycle_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_cycle_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("runner_name"),
    )
    for name in (
        "runner_name",
        "status",
        "last_started_at",
        "last_heartbeat_at",
        "last_completed_cycle_at",
        "current_cycle_started_at",
        "created_at",
        "updated_at",
    ):
        op.create_index(f"ix_shadow_runner_states_{name}", "shadow_runner_states", [name])

    op.create_table(
        "shadow_runner_cycles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("runner_state_id_ref", sa.Integer(), sa.ForeignKey("shadow_runner_states.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cycle_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cycle_finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("ingestion_summary_json", sa.Text(), nullable=True),
        sa.Column("selection_summary_json", sa.Text(), nullable=True),
        sa.Column("shadow_summary_json", sa.Text(), nullable=True),
        sa.Column("notification_summary_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("runner_state_id_ref", "cycle_started_at", "cycle_finished_at", "status", "created_at", "updated_at"):
        op.create_index(f"ix_shadow_runner_cycles_{name}", "shadow_runner_cycles", [name])

    op.create_table(
        "shadow_runner_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("runner_state_id_ref", sa.Integer(), sa.ForeignKey("shadow_runner_states.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("runner_state_id_ref", "event_time", "event_type", "severity", "created_at"):
        op.create_index(f"ix_shadow_runner_events_{name}", "shadow_runner_events", [name])


def downgrade() -> None:
    for table, indexes in (
        ("shadow_runner_events", ["runner_state_id_ref", "event_time", "event_type", "severity", "created_at"]),
        ("shadow_runner_cycles", ["runner_state_id_ref", "cycle_started_at", "cycle_finished_at", "status", "created_at", "updated_at"]),
        (
            "shadow_runner_states",
            ["runner_name", "status", "last_started_at", "last_heartbeat_at", "last_completed_cycle_at", "current_cycle_started_at", "created_at", "updated_at"],
        ),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
