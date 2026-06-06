"""add feature flags

Revision ID: 20260601_0003
Revises: 20260601_0002
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260601_0003"
down_revision = "20260601_0002"
branch_labels = None
depends_on = None


feature_flag_scope = sa.Enum(
    "global",
    "plan",
    "user",
    name="featureflagscope",
)


def upgrade() -> None:
    feature_flag_scope.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "feature_flags",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("feature_name", sa.String(length=100), nullable=False),
        sa.Column("scope", feature_flag_scope, nullable=False),
        sa.Column("plan_name", sa.String(length=50), nullable=True),
        sa.Column("user_id", sa.String(length=255), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_feature_flags_feature_name",
        "feature_flags",
        ["feature_name"],
    )
    op.create_index(
        "ix_feature_flags_user_id",
        "feature_flags",
        ["user_id"],
    )
    op.create_index(
        "ix_feature_flags_name_scope",
        "feature_flags",
        ["feature_name", "scope"],
    )


def downgrade() -> None:
    op.drop_index("ix_feature_flags_name_scope", table_name="feature_flags")
    op.drop_index("ix_feature_flags_user_id", table_name="feature_flags")
    op.drop_index("ix_feature_flags_feature_name", table_name="feature_flags")
    op.drop_table("feature_flags")
    feature_flag_scope.drop(op.get_bind(), checkfirst=True)
