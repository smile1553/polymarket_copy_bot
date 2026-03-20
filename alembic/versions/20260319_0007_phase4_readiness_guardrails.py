"""phase4 readiness guardrails

Revision ID: 20260319_0007
Revises: 20260319_0006
Create Date: 2026-03-19 23:50:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0007"
down_revision = "20260319_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "connector_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("venue_name", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("capabilities_json", sa.Text(), nullable=True),
        sa.Column("config_schema_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_connector_profiles_name", "connector_profiles", ["name"])
    op.create_index("ix_connector_profiles_venue_name", "connector_profiles", ["venue_name"])
    op.create_index("ix_connector_profiles_mode", "connector_profiles", ["mode"])
    op.create_index("ix_connector_profiles_is_enabled", "connector_profiles", ["is_enabled"])
    op.create_index("ix_connector_profiles_is_default", "connector_profiles", ["is_default"])
    op.create_index("ix_connector_profiles_created_at", "connector_profiles", ["created_at"])
    op.create_index("ix_connector_profiles_updated_at", "connector_profiles", ["updated_at"])

    op.create_table(
        "environment_guardrails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("environment_name", sa.String(length=100), nullable=False),
        sa.Column("allow_stub_execution", sa.Boolean(), nullable=False),
        sa.Column("allow_future_live_mode", sa.Boolean(), nullable=False),
        sa.Column("require_explicit_live_opt_in", sa.Boolean(), nullable=False),
        sa.Column("require_dual_confirmation", sa.Boolean(), nullable=False),
        sa.Column("require_readiness_pass", sa.Boolean(), nullable=False),
        sa.Column("emergency_stop_default_on", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("environment_name"),
    )
    op.create_index("ix_environment_guardrails_environment_name", "environment_guardrails", ["environment_name"])
    op.create_index("ix_environment_guardrails_created_at", "environment_guardrails", ["created_at"])
    op.create_index("ix_environment_guardrails_updated_at", "environment_guardrails", ["updated_at"])

    op.create_table(
        "readiness_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("connector_profile_id_ref", sa.Integer(), nullable=True),
        sa.Column("signer_profile_id_ref", sa.Integer(), nullable=True),
        sa.Column("report_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("checks_total", sa.Integer(), nullable=False),
        sa.Column("checks_passed", sa.Integer(), nullable=False),
        sa.Column("checks_failed", sa.Integer(), nullable=False),
        sa.Column("checks_warning", sa.Integer(), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["connector_profile_id_ref"], ["connector_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["signer_profile_id_ref"], ["signer_profiles.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_readiness_reports_connector_profile_id_ref", "readiness_reports", ["connector_profile_id_ref"])
    op.create_index("ix_readiness_reports_signer_profile_id_ref", "readiness_reports", ["signer_profile_id_ref"])
    op.create_index("ix_readiness_reports_report_name", "readiness_reports", ["report_name"])
    op.create_index("ix_readiness_reports_status", "readiness_reports", ["status"])
    op.create_index("ix_readiness_reports_generated_at", "readiness_reports", ["generated_at"])
    op.create_index("ix_readiness_reports_created_at", "readiness_reports", ["created_at"])

    op.create_table(
        "config_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor", sa.String(length=255), nullable=True),
        sa.Column("config_type", sa.String(length=64), nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("before_json", sa.Text(), nullable=True),
        sa.Column("after_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_config_audit_logs_actor", "config_audit_logs", ["actor"])
    op.create_index("ix_config_audit_logs_config_type", "config_audit_logs", ["config_type"])
    op.create_index("ix_config_audit_logs_reference_id", "config_audit_logs", ["reference_id"])
    op.create_index("ix_config_audit_logs_action_type", "config_audit_logs", ["action_type"])
    op.create_index("ix_config_audit_logs_created_at", "config_audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_config_audit_logs_created_at", table_name="config_audit_logs")
    op.drop_index("ix_config_audit_logs_action_type", table_name="config_audit_logs")
    op.drop_index("ix_config_audit_logs_reference_id", table_name="config_audit_logs")
    op.drop_index("ix_config_audit_logs_config_type", table_name="config_audit_logs")
    op.drop_index("ix_config_audit_logs_actor", table_name="config_audit_logs")
    op.drop_table("config_audit_logs")

    op.drop_index("ix_readiness_reports_created_at", table_name="readiness_reports")
    op.drop_index("ix_readiness_reports_generated_at", table_name="readiness_reports")
    op.drop_index("ix_readiness_reports_status", table_name="readiness_reports")
    op.drop_index("ix_readiness_reports_report_name", table_name="readiness_reports")
    op.drop_index("ix_readiness_reports_signer_profile_id_ref", table_name="readiness_reports")
    op.drop_index("ix_readiness_reports_connector_profile_id_ref", table_name="readiness_reports")
    op.drop_table("readiness_reports")

    op.drop_index("ix_environment_guardrails_updated_at", table_name="environment_guardrails")
    op.drop_index("ix_environment_guardrails_created_at", table_name="environment_guardrails")
    op.drop_index("ix_environment_guardrails_environment_name", table_name="environment_guardrails")
    op.drop_table("environment_guardrails")

    op.drop_index("ix_connector_profiles_updated_at", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_created_at", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_is_default", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_is_enabled", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_mode", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_venue_name", table_name="connector_profiles")
    op.drop_index("ix_connector_profiles_name", table_name="connector_profiles")
    op.drop_table("connector_profiles")
