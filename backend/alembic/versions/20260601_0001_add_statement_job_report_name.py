"""add statement job report name

Revision ID: 20260601_0001
Revises:
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20260601_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("statement_jobs", sa.Column("report_name", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("statement_jobs", "report_name")
