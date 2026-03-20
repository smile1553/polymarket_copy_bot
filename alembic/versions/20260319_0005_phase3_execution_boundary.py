"""phase3 execution boundary

Revision ID: 20260319_0005
Revises: 20260319_0004
Create Date: 2026-03-19 23:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0005"
down_revision = "20260319_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "execution_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("signal_id_ref", sa.Integer(), nullable=True),
        sa.Column("paper_order_id_ref", sa.Integer(), nullable=True),
        sa.Column("execution_mode", sa.String(length=32), nullable=False),
        sa.Column("requested_action", sa.String(length=32), nullable=False),
        sa.Column("trader_id_ref", sa.Integer(), nullable=True),
        sa.Column("market_id_ref", sa.Integer(), nullable=True),
        sa.Column("outcome_id_ref", sa.Integer(), nullable=True),
        sa.Column("side", sa.String(length=20), nullable=True),
        sa.Column("requested_price", sa.Float(), nullable=True),
        sa.Column("requested_quantity", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("validation_summary_json", sa.Text(), nullable=True),
        sa.Column("request_payload_json", sa.Text(), nullable=True),
        sa.Column("response_payload_json", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["signal_id_ref"], ["trade_signals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["paper_order_id_ref"], ["paper_orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["trader_id_ref"], ["traders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["market_id_ref"], ["markets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["outcome_id_ref"], ["market_outcomes.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_execution_requests_signal_id_ref", "execution_requests", ["signal_id_ref"])
    op.create_index("ix_execution_requests_paper_order_id_ref", "execution_requests", ["paper_order_id_ref"])
    op.create_index("ix_execution_requests_execution_mode", "execution_requests", ["execution_mode"])
    op.create_index("ix_execution_requests_requested_action", "execution_requests", ["requested_action"])
    op.create_index("ix_execution_requests_trader_id_ref", "execution_requests", ["trader_id_ref"])
    op.create_index("ix_execution_requests_market_id_ref", "execution_requests", ["market_id_ref"])
    op.create_index("ix_execution_requests_outcome_id_ref", "execution_requests", ["outcome_id_ref"])
    op.create_index("ix_execution_requests_side", "execution_requests", ["side"])
    op.create_index("ix_execution_requests_status", "execution_requests", ["status"])
    op.create_index("ix_execution_requests_created_at", "execution_requests", ["created_at"])

    op.create_table(
        "execution_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("execution_request_id_ref", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("event_level", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["execution_request_id_ref"], ["execution_requests.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_execution_audit_logs_execution_request_id_ref", "execution_audit_logs", ["execution_request_id_ref"])
    op.create_index("ix_execution_audit_logs_event_type", "execution_audit_logs", ["event_type"])
    op.create_index("ix_execution_audit_logs_event_level", "execution_audit_logs", ["event_level"])
    op.create_index("ix_execution_audit_logs_created_at", "execution_audit_logs", ["created_at"])

    op.create_table(
        "signer_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_signer_profiles_name", "signer_profiles", ["name"])
    op.create_index("ix_signer_profiles_mode", "signer_profiles", ["mode"])
    op.create_index("ix_signer_profiles_is_active", "signer_profiles", ["is_active"])
    op.create_index("ix_signer_profiles_created_at", "signer_profiles", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_signer_profiles_created_at", table_name="signer_profiles")
    op.drop_index("ix_signer_profiles_is_active", table_name="signer_profiles")
    op.drop_index("ix_signer_profiles_mode", table_name="signer_profiles")
    op.drop_index("ix_signer_profiles_name", table_name="signer_profiles")
    op.drop_table("signer_profiles")

    op.drop_index("ix_execution_audit_logs_created_at", table_name="execution_audit_logs")
    op.drop_index("ix_execution_audit_logs_event_level", table_name="execution_audit_logs")
    op.drop_index("ix_execution_audit_logs_event_type", table_name="execution_audit_logs")
    op.drop_index("ix_execution_audit_logs_execution_request_id_ref", table_name="execution_audit_logs")
    op.drop_table("execution_audit_logs")

    op.drop_index("ix_execution_requests_created_at", table_name="execution_requests")
    op.drop_index("ix_execution_requests_status", table_name="execution_requests")
    op.drop_index("ix_execution_requests_side", table_name="execution_requests")
    op.drop_index("ix_execution_requests_outcome_id_ref", table_name="execution_requests")
    op.drop_index("ix_execution_requests_market_id_ref", table_name="execution_requests")
    op.drop_index("ix_execution_requests_trader_id_ref", table_name="execution_requests")
    op.drop_index("ix_execution_requests_requested_action", table_name="execution_requests")
    op.drop_index("ix_execution_requests_execution_mode", table_name="execution_requests")
    op.drop_index("ix_execution_requests_paper_order_id_ref", table_name="execution_requests")
    op.drop_index("ix_execution_requests_signal_id_ref", table_name="execution_requests")
    op.drop_table("execution_requests")
