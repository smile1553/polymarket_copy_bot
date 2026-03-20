"""phase35 venue adapter

Revision ID: 20260319_0006
Revises: 20260319_0005
Create Date: 2026-03-19 23:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260319_0006"
down_revision = "20260319_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "venue_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("execution_request_id_ref", sa.Integer(), nullable=True),
        sa.Column("venue_name", sa.String(length=64), nullable=False),
        sa.Column("venue_order_id", sa.String(length=255), nullable=False),
        sa.Column("client_order_id", sa.String(length=255), nullable=False),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("request_payload_json", sa.Text(), nullable=True),
        sa.Column("response_payload_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["execution_request_id_ref"], ["execution_requests.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_venue_orders_execution_request_id_ref", "venue_orders", ["execution_request_id_ref"])
    op.create_index("ix_venue_orders_venue_name", "venue_orders", ["venue_name"])
    op.create_index("ix_venue_orders_venue_order_id", "venue_orders", ["venue_order_id"])
    op.create_index("ix_venue_orders_client_order_id", "venue_orders", ["client_order_id"])
    op.create_index("ix_venue_orders_action_type", "venue_orders", ["action_type"])
    op.create_index("ix_venue_orders_status", "venue_orders", ["status"])
    op.create_index("ix_venue_orders_created_at", "venue_orders", ["created_at"])
    op.create_index("ix_venue_orders_updated_at", "venue_orders", ["updated_at"])

    op.create_table(
        "venue_order_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue_order_id_ref", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("event_message", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["venue_order_id_ref"], ["venue_orders.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_venue_order_events_venue_order_id_ref", "venue_order_events", ["venue_order_id_ref"])
    op.create_index("ix_venue_order_events_event_type", "venue_order_events", ["event_type"])
    op.create_index("ix_venue_order_events_created_at", "venue_order_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_venue_order_events_created_at", table_name="venue_order_events")
    op.drop_index("ix_venue_order_events_event_type", table_name="venue_order_events")
    op.drop_index("ix_venue_order_events_venue_order_id_ref", table_name="venue_order_events")
    op.drop_table("venue_order_events")

    op.drop_index("ix_venue_orders_updated_at", table_name="venue_orders")
    op.drop_index("ix_venue_orders_created_at", table_name="venue_orders")
    op.drop_index("ix_venue_orders_status", table_name="venue_orders")
    op.drop_index("ix_venue_orders_action_type", table_name="venue_orders")
    op.drop_index("ix_venue_orders_client_order_id", table_name="venue_orders")
    op.drop_index("ix_venue_orders_venue_order_id", table_name="venue_orders")
    op.drop_index("ix_venue_orders_venue_name", table_name="venue_orders")
    op.drop_index("ix_venue_orders_execution_request_id_ref", table_name="venue_orders")
    op.drop_table("venue_orders")
