"""add unresolved transactions queue

Revision ID: 20260601_0007
Revises: 20260601_0006
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260601_0007"
down_revision = "20260601_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unresolved_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("job_id", sa.String(length=255), nullable=False),
        sa.Column("client_account_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("client_account_name", sa.String(length=255), nullable=True),
        sa.Column("client_account_colour", sa.String(length=7), nullable=True),
        sa.Column("transaction_id", sa.String(length=255), nullable=False),
        sa.Column("trans_date", sa.String(length=30), nullable=True),
        sa.Column("description_raw", sa.Text(), nullable=True),
        sa.Column("counterparty_name", sa.String(length=255), nullable=True),
        sa.Column("counterparty_bank", sa.String(length=100), nullable=True),
        sa.Column("direction", sa.String(length=10), nullable=True),
        sa.Column("debit", sa.Float(), nullable=False),
        sa.Column("credit", sa.Float(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("transaction_type", sa.String(length=100), nullable=True),
        sa.Column("current_category", sa.String(length=100), nullable=True),
        sa.Column("classification_note", sa.Text(), nullable=True),
        sa.Column("confidence", sa.String(length=20), nullable=True),
        sa.Column("is_large_amount", sa.Boolean(), nullable=False),
        sa.Column("is_resolved", sa.Boolean(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_method", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["client_account_id"], ["client_accounts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "transaction_id", name="uq_unresolved_job_transaction"),
    )
    op.create_index("ix_unresolved_transactions_user_id", "unresolved_transactions", ["user_id"])
    op.create_index("ix_unresolved_transactions_job_id", "unresolved_transactions", ["job_id"])
    op.create_index("ix_unresolved_transactions_client_account_id", "unresolved_transactions", ["client_account_id"])
    op.create_index("ix_unresolved_transactions_transaction_id", "unresolved_transactions", ["transaction_id"])
    op.create_index("ix_unresolved_transactions_is_resolved", "unresolved_transactions", ["is_resolved"])
    op.create_index("ix_unresolved_user_active", "unresolved_transactions", ["user_id", "is_resolved", "amount"])
    op.create_index("ix_unresolved_client", "unresolved_transactions", ["user_id", "client_account_id", "is_resolved"])
    op.create_index("ix_unresolved_job", "unresolved_transactions", ["job_id", "is_resolved"])


def downgrade() -> None:
    op.drop_index("ix_unresolved_job", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_client", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_user_active", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_transactions_is_resolved", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_transactions_transaction_id", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_transactions_client_account_id", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_transactions_job_id", table_name="unresolved_transactions")
    op.drop_index("ix_unresolved_transactions_user_id", table_name="unresolved_transactions")
    op.drop_table("unresolved_transactions")
