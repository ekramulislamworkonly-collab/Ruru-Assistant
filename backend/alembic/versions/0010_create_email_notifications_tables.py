"""create email notifications tables

Revision ID: 0010_create_email_notifications
Revises: 0009_create_application_tracking
Create Date: 2026-12-03 15:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0010_create_email_notifications"
down_revision: Union[str, Sequence[str], None] = "0009_create_application_tracking"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), nullable=False),
        sa.Column("recipient_email", sa.String(length=255), nullable=True),
        sa.Column("new_relevant_job", sa.Boolean(), nullable=False),
        sa.Column("job_matching_completed", sa.Boolean(), nullable=False),
        sa.Column("customized_resume_generated", sa.Boolean(), nullable=False),
        sa.Column("application_awaiting_approval", sa.Boolean(), nullable=False),
        sa.Column("application_submitted", sa.Boolean(), nullable=False),
        sa.Column("application_failed", sa.Boolean(), nullable=False),
        sa.Column("interview_reminder", sa.Boolean(), nullable=False),
        sa.Column("daily_discovery_summary", sa.Boolean(), nullable=False),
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
        sa.UniqueConstraint("user_id", name="uq_notification_pref_user"),
    )
    op.create_index(
        op.f("ix_notification_preferences_user_id"),
        "notification_preferences",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "notification_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("recipient", sa.String(length=255), nullable=False),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("delivery_status", sa.String(length=40), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("related_job_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("related_application_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["related_application_id"],
            ["job_applications.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["related_job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notification_logs_user_id"), "notification_logs", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_notification_logs_notification_type"),
        "notification_logs",
        ["notification_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_logs_delivery_status"),
        "notification_logs",
        ["delivery_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_logs_related_job_id"),
        "notification_logs",
        ["related_job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_logs_related_application_id"),
        "notification_logs",
        ["related_application_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_notification_logs_related_application_id"), table_name="notification_logs")
    op.drop_index(op.f("ix_notification_logs_related_job_id"), table_name="notification_logs")
    op.drop_index(op.f("ix_notification_logs_delivery_status"), table_name="notification_logs")
    op.drop_index(op.f("ix_notification_logs_notification_type"), table_name="notification_logs")
    op.drop_index(op.f("ix_notification_logs_user_id"), table_name="notification_logs")
    op.drop_table("notification_logs")

    op.drop_index(op.f("ix_notification_preferences_user_id"), table_name="notification_preferences")
    op.drop_table("notification_preferences")
