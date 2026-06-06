"""add statement job page count

Revision ID: 20260601_0006
Revises: 20260601_0005
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20260601_0006"
down_revision = "20260601_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "statement_jobs",
        sa.Column("page_count", sa.Integer(), nullable=True, server_default="1"),
    )


def downgrade() -> None:
    op.drop_column("statement_jobs", "page_count")
