"""create job sources table

Revision ID: 0003_create_job_sources
Revises: 0002_create_master_resumes
Create Date: 2026-12-03 12:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_create_job_sources"
down_revision: Union[str, Sequence[str], None] = "0002_create_master_resumes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "job_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("monitoring_interval_minutes", sa.Integer(), nullable=False, server_default=sa.text("60")),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("connection_status", sa.String(length=30), nullable=False, server_default=sa.text("'untested'")),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_successful_scan_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("telegram_bot_token", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_sources_user_id"), "job_sources", ["user_id"], unique=False)
    op.create_index(op.f("ix_job_sources_source_type"), "job_sources", ["source_type"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_job_sources_source_type"), table_name="job_sources")
    op.drop_index(op.f("ix_job_sources_user_id"), table_name="job_sources")
    op.drop_table("job_sources")
