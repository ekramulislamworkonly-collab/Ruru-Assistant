"""create application tracking columns and activity logs table

Revision ID: 0009_create_application_tracking
Revises: 0008_create_job_applications
Create Date: 2026-12-03 15:36:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0009_create_application_tracking"
down_revision: Union[str, Sequence[str], None] = "0008_create_job_applications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("job_applications", sa.Column("match_score_snapshot", sa.Integer(), nullable=True))
    op.add_column("job_applications", sa.Column("notes", sa.Text(), nullable=True))

    op.create_table(
        "application_activity_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("application_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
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
        sa.ForeignKeyConstraint(["application_id"], ["job_applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_application_activity_logs_application_id"),
        "application_activity_logs",
        ["application_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_application_activity_logs_user_id"),
        "application_activity_logs",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_application_activity_logs_user_id"), table_name="application_activity_logs")
    op.drop_index(
        op.f("ix_application_activity_logs_application_id"),
        table_name="application_activity_logs",
    )
    op.drop_table("application_activity_logs")
    op.drop_column("job_applications", "notes")
    op.drop_column("job_applications", "match_score_snapshot")
