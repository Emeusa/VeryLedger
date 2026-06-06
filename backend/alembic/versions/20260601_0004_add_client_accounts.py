"""add client accounts

Revision ID: 20260601_0004
Revises: 20260601_0003
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260601_0004"
down_revision = "20260601_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("colour", sa.String(length=7), nullable=True, server_default="#3b82f6"),
        sa.Column("business_type", sa.String(length=50), nullable=True),
        sa.Column("contact_name", sa.String(length=255), nullable=True),
        sa.Column("contact_phone", sa.String(length=20), nullable=True),
        sa.Column("cac_number", sa.String(length=50), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("invited_client_email", sa.String(length=255), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=True, server_default=sa.false()),
        sa.Column("report_count", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("last_report_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_client_accounts_user_id",
        "client_accounts",
        ["user_id"],
    )
    op.create_index(
        "ix_client_accounts_user",
        "client_accounts",
        ["user_id", "is_archived"],
    )

    op.add_column(
        "statement_jobs",
        sa.Column("client_account_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_statement_jobs_client_account_id",
        "statement_jobs",
        ["client_account_id"],
    )
    op.create_foreign_key(
        "fk_statement_jobs_client_account_id_client_accounts",
        "statement_jobs",
        "client_accounts",
        ["client_account_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_statement_jobs_client_account_id_client_accounts",
        "statement_jobs",
        type_="foreignkey",
    )
    op.drop_index("ix_statement_jobs_client_account_id", table_name="statement_jobs")
    op.drop_column("statement_jobs", "client_account_id")
    op.drop_index("ix_client_accounts_user", table_name="client_accounts")
    op.drop_index("ix_client_accounts_user_id", table_name="client_accounts")
    op.drop_table("client_accounts")
