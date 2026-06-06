"""add user custom category labels

Revision ID: 20260601_0002
Revises: 20260601_0001
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260601_0002"
down_revision = "20260601_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_custom_category_labels",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("accounting_category", sa.String(length=100), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("normalized_label", sa.String(length=80), nullable=False),
        sa.Column("use_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "accounting_category",
            "normalized_label",
            name="uq_custom_label_user_category_normalized",
        ),
    )
    op.create_index(
        "ix_user_custom_category_labels_user_id",
        "user_custom_category_labels",
        ["user_id"],
    )
    op.create_index(
        "ix_custom_labels_user_category",
        "user_custom_category_labels",
        ["user_id", "accounting_category"],
    )


def downgrade() -> None:
    op.drop_index("ix_custom_labels_user_category", table_name="user_custom_category_labels")
    op.drop_index("ix_user_custom_category_labels_user_id", table_name="user_custom_category_labels")
    op.drop_table("user_custom_category_labels")
