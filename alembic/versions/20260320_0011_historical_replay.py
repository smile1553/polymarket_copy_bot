"""historical replay

Revision ID: 20260320_0011
Revises: 20260320_0010
Create Date: 2026-03-20 05:55:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0011"
down_revision = "20260320_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "replay_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("from_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("to_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tracked_wallets_json", sa.Text(), nullable=True),
        sa.Column("profile_config_json", sa.Text(), nullable=True),
        sa.Column("result_summary_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("name", "status", "started_at", "finished_at", "from_time", "to_time", "created_at", "updated_at"):
        op.create_index(f"ix_replay_runs_{name}", "replay_runs", [name])

    op.create_table(
        "replay_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("replay_run_id_ref", sa.Integer(), sa.ForeignKey("replay_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("replay_run_id_ref", "event_time", "event_type", "source_type", "source_id", "created_at"):
        op.create_index(f"ix_replay_events_{name}", "replay_events", [name])

    op.create_table(
        "replay_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("replay_run_id_ref", sa.Integer(), sa.ForeignKey("replay_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("final_equity", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("unrealized_pnl", sa.Float(), nullable=False),
        sa.Column("max_drawdown_pct", sa.Float(), nullable=False),
        sa.Column("total_followed_trades", sa.Integer(), nullable=False),
        sa.Column("total_skipped_trades", sa.Integer(), nullable=False),
        sa.Column("total_rejected_by_risk", sa.Integer(), nullable=False),
        sa.Column("total_rotation_events", sa.Integer(), nullable=False),
        sa.Column("halt_triggered", sa.Boolean(), nullable=False),
        sa.Column("halt_reason", sa.Text(), nullable=True),
        sa.Column("result_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("replay_run_id_ref", "created_at"):
        op.create_index(f"ix_replay_results_{name}", "replay_results", [name])


def downgrade() -> None:
    for table, indexes in (
        ("replay_results", ["replay_run_id_ref", "created_at"]),
        ("replay_events", ["replay_run_id_ref", "event_time", "event_type", "source_type", "source_id", "created_at"]),
        ("replay_runs", ["name", "status", "started_at", "finished_at", "from_time", "to_time", "created_at", "updated_at"]),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
