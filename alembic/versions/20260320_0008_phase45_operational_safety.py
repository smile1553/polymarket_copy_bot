"""phase45 operational safety

Revision ID: 20260320_0008
Revises: 20260319_0007
Create Date: 2026-03-20 00:20:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260320_0008"
down_revision = "20260319_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "threat_model_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("attack_scenario", sa.Text(), nullable=False),
        sa.Column("impact_level", sa.String(length=20), nullable=False),
        sa.Column("likelihood_level", sa.String(length=20), nullable=False),
        sa.Column("mitigation_status", sa.String(length=32), nullable=False),
        sa.Column("mitigations_json", sa.Text(), nullable=True),
        sa.Column("residual_risk_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_threat_model_entries_category", "threat_model_entries", ["category"])
    op.create_index("ix_threat_model_entries_title", "threat_model_entries", ["title"])
    op.create_index("ix_threat_model_entries_impact_level", "threat_model_entries", ["impact_level"])
    op.create_index("ix_threat_model_entries_likelihood_level", "threat_model_entries", ["likelihood_level"])
    op.create_index("ix_threat_model_entries_mitigation_status", "threat_model_entries", ["mitigation_status"])
    op.create_index("ix_threat_model_entries_created_at", "threat_model_entries", ["created_at"])
    op.create_index("ix_threat_model_entries_updated_at", "threat_model_entries", ["updated_at"])

    op.create_table(
        "deployment_checklists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("environment_name", sa.String(length=100), nullable=False),
        sa.Column("checklist_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("items_total", sa.Integer(), nullable=False),
        sa.Column("items_passed", sa.Integer(), nullable=False),
        sa.Column("items_failed", sa.Integer(), nullable=False),
        sa.Column("items_warning", sa.Integer(), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_deployment_checklists_name", "deployment_checklists", ["name"])
    op.create_index("ix_deployment_checklists_environment_name", "deployment_checklists", ["environment_name"])
    op.create_index("ix_deployment_checklists_checklist_type", "deployment_checklists", ["checklist_type"])
    op.create_index("ix_deployment_checklists_status", "deployment_checklists", ["status"])
    op.create_index("ix_deployment_checklists_generated_at", "deployment_checklists", ["generated_at"])
    op.create_index("ix_deployment_checklists_created_at", "deployment_checklists", ["created_at"])

    op.create_table(
        "operational_runbooks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("runbook_type", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_operational_runbooks_name", "operational_runbooks", ["name"])
    op.create_index("ix_operational_runbooks_runbook_type", "operational_runbooks", ["runbook_type"])
    op.create_index("ix_operational_runbooks_is_active", "operational_runbooks", ["is_active"])
    op.create_index("ix_operational_runbooks_created_at", "operational_runbooks", ["created_at"])
    op.create_index("ix_operational_runbooks_updated_at", "operational_runbooks", ["updated_at"])

    op.create_table(
        "security_review_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("report_name", sa.String(length=255), nullable=False),
        sa.Column("environment_name", sa.String(length=100), nullable=False),
        sa.Column("overall_status", sa.String(length=20), nullable=False),
        sa.Column("findings_total", sa.Integer(), nullable=False),
        sa.Column("findings_critical", sa.Integer(), nullable=False),
        sa.Column("findings_high", sa.Integer(), nullable=False),
        sa.Column("findings_medium", sa.Integer(), nullable=False),
        sa.Column("findings_low", sa.Integer(), nullable=False),
        sa.Column("report_json", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_security_review_reports_report_name", "security_review_reports", ["report_name"])
    op.create_index("ix_security_review_reports_environment_name", "security_review_reports", ["environment_name"])
    op.create_index("ix_security_review_reports_overall_status", "security_review_reports", ["overall_status"])
    op.create_index("ix_security_review_reports_generated_at", "security_review_reports", ["generated_at"])
    op.create_index("ix_security_review_reports_created_at", "security_review_reports", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_security_review_reports_created_at", table_name="security_review_reports")
    op.drop_index("ix_security_review_reports_generated_at", table_name="security_review_reports")
    op.drop_index("ix_security_review_reports_overall_status", table_name="security_review_reports")
    op.drop_index("ix_security_review_reports_environment_name", table_name="security_review_reports")
    op.drop_index("ix_security_review_reports_report_name", table_name="security_review_reports")
    op.drop_table("security_review_reports")

    op.drop_index("ix_operational_runbooks_updated_at", table_name="operational_runbooks")
    op.drop_index("ix_operational_runbooks_created_at", table_name="operational_runbooks")
    op.drop_index("ix_operational_runbooks_is_active", table_name="operational_runbooks")
    op.drop_index("ix_operational_runbooks_runbook_type", table_name="operational_runbooks")
    op.drop_index("ix_operational_runbooks_name", table_name="operational_runbooks")
    op.drop_table("operational_runbooks")

    op.drop_index("ix_deployment_checklists_created_at", table_name="deployment_checklists")
    op.drop_index("ix_deployment_checklists_generated_at", table_name="deployment_checklists")
    op.drop_index("ix_deployment_checklists_status", table_name="deployment_checklists")
    op.drop_index("ix_deployment_checklists_checklist_type", table_name="deployment_checklists")
    op.drop_index("ix_deployment_checklists_environment_name", table_name="deployment_checklists")
    op.drop_index("ix_deployment_checklists_name", table_name="deployment_checklists")
    op.drop_table("deployment_checklists")

    op.drop_index("ix_threat_model_entries_updated_at", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_created_at", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_mitigation_status", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_likelihood_level", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_impact_level", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_title", table_name="threat_model_entries")
    op.drop_index("ix_threat_model_entries_category", table_name="threat_model_entries")
    op.drop_table("threat_model_entries")
