"""add statement job latest net position

Revision ID: 20260601_0008
Revises: 20260601_0007
Create Date: 2026-06-01
"""

from alembic import op
import sqlalchemy as sa


revision = "20260601_0008"
down_revision = "20260601_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "statement_jobs",
        sa.Column("latest_net_position", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("statement_jobs", "latest_net_position")
