"""add subscription models

Revision ID: 20260601_0005
Revises: 20260601_0004
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260601_0005"
down_revision = "20260601_0004"
branch_labels = None
depends_on = None


plan_name_enum = sa.Enum(
    "free",
    "business",
    "practice",
    name="planname",
)
subscription_status_enum = sa.Enum(
    "trialing",
    "active",
    "past_due",
    "cancelled",
    "expired",
    name="subscriptionstatus",
)


def upgrade() -> None:
    bind = op.get_bind()
    plan_name_enum.create(bind, checkfirst=True)
    subscription_status_enum.create(bind, checkfirst=True)

    op.add_column(
        "user_profiles",
        sa.Column("firm_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("firm_logo_key", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("extra_clients_purchased", sa.Integer(), nullable=True, server_default="0"),
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("plan", plan_name_enum, nullable=False),
        sa.Column("status", subscription_status_enum, nullable=False),
        sa.Column("paystack_subscription_code", sa.String(length=255), nullable=True),
        sa.Column("paystack_customer_code", sa.String(length=255), nullable=True),
        sa.Column("paystack_plan_code", sa.String(length=255), nullable=True),
        sa.Column("paystack_email_token", sa.String(length=255), nullable=True),
        sa.Column("is_on_trial", sa.Boolean(), nullable=True),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("has_used_trial", sa.Boolean(), nullable=True),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_retry_count", sa.Integer(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("paystack_subscription_code"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])

    op.create_table(
        "usage_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("plan_at_period_start", plan_name_enum, nullable=False),
        sa.Column("uploads_used", sa.Integer(), nullable=True),
        sa.Column("pages_used", sa.Integer(), nullable=True),
        sa.Column("upload_warning_sent", sa.Boolean(), nullable=True),
        sa.Column("page_warning_sent", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usage_records_user_id", "usage_records", ["user_id"])
    op.create_index("ix_usage_user_period", "usage_records", ["user_id", "period_start"])

    op.create_table(
        "subscription_addons",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("addon_type", sa.String(length=50), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("unit_price_kobo", sa.Integer(), nullable=False),
        sa.Column("paystack_subscription_code", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_subscription_addons_user_id", "subscription_addons", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_subscription_addons_user_id", table_name="subscription_addons")
    op.drop_table("subscription_addons")
    op.drop_index("ix_usage_user_period", table_name="usage_records")
    op.drop_index("ix_usage_records_user_id", table_name="usage_records")
    op.drop_table("usage_records")
    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_column("user_profiles", "extra_clients_purchased")
    op.drop_column("user_profiles", "firm_logo_key")
    op.drop_column("user_profiles", "firm_name")

    bind = op.get_bind()
    subscription_status_enum.drop(bind, checkfirst=True)
    plan_name_enum.drop(bind, checkfirst=True)
