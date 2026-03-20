"""evaluation comparison layer

Revision ID: 20260320_0013
Revises: 20260320_0012
Create Date: 2026-03-20 10:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0013"
down_revision = "20260320_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evaluation_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("from_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("to_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("subject_type", sa.String(length=64), nullable=True),
        sa.Column("subject_ids_json", sa.Text(), nullable=True),
        sa.Column("summary_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("name", "report_type", "status", "from_time", "to_time", "subject_type", "created_at", "updated_at"):
        op.create_index(f"ix_evaluation_reports_{name}", "evaluation_reports", [name])

    op.create_table(
        "evaluation_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("evaluation_report_id_ref", sa.Integer(), sa.ForeignKey("evaluation_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("metric_name", sa.String(length=128), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("metric_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("evaluation_report_id_ref", "metric_name", "created_at"):
        op.create_index(f"ix_evaluation_metrics_{name}", "evaluation_metrics", [name])

    op.create_table(
        "config_comparison_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("baseline_config_json", sa.Text(), nullable=False),
        sa.Column("candidate_config_json", sa.Text(), nullable=False),
        sa.Column("replay_run_ids_json", sa.Text(), nullable=True),
        sa.Column("comparison_summary_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for name in ("name", "created_at", "updated_at"):
        op.create_index(f"ix_config_comparison_runs_{name}", "config_comparison_runs", [name])


def downgrade() -> None:
    for table, indexes in (
        ("config_comparison_runs", ["name", "created_at", "updated_at"]),
        ("evaluation_metrics", ["evaluation_report_id_ref", "metric_name", "created_at"]),
        ("evaluation_reports", ["name", "report_type", "status", "from_time", "to_time", "subject_type", "created_at", "updated_at"]),
    ):
        for name in indexes:
            op.drop_index(f"ix_{table}_{name}", table_name=table)
        op.drop_table(table)
