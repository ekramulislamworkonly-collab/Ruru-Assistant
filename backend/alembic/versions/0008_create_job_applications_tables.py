"""create job applications table

Revision ID: 0008_create_job_applications
Revises: 0007_create_cover_letters
Create Date: 2026-12-03 14:02:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0008_create_job_applications"
down_revision: Union[str, Sequence[str], None] = "0007_create_cover_letters"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "job_applications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customized_resume_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("cover_letter_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("adapter_name", sa.String(length=80), nullable=False),
        sa.Column("target_url", sa.String(length=1000), nullable=False),
        sa.Column("is_test_mode", sa.Boolean(), nullable=False),
        sa.Column("automation_supported", sa.Boolean(), nullable=False),
        sa.Column("execution_mode", sa.String(length=30), nullable=False),
        sa.Column("blocked_reason", sa.String(length=100), nullable=True),
        sa.Column("detected_fields", sa.JSON(), nullable=False),
        sa.Column("filled_payload", sa.JSON(), nullable=False),
        sa.Column("unknown_questions", sa.JSON(), nullable=False),
        sa.Column("legal_declarations", sa.JSON(), nullable=False),
        sa.Column("resume_attached", sa.Boolean(), nullable=False),
        sa.Column("cover_letter_attached", sa.Boolean(), nullable=False),
        sa.Column("user_approved", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmation_id", sa.String(length=150), nullable=True),
        sa.Column("confirmation_message", sa.Text(), nullable=True),
        sa.Column("confirmation_url", sa.String(length=1000), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("step_logs", sa.JSON(), nullable=False),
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
            ["cover_letter_version_id"],
            ["cover_letter_versions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customized_resume_version_id"],
            ["customized_resume_versions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "job_id", name="uq_job_application_user_job"),
    )
    op.create_index(op.f("ix_job_applications_user_id"), "job_applications", ["user_id"], unique=False)
    op.create_index(op.f("ix_job_applications_job_id"), "job_applications", ["job_id"], unique=False)
    op.create_index(op.f("ix_job_applications_status"), "job_applications", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_job_applications_status"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_job_id"), table_name="job_applications")
    op.drop_index(op.f("ix_job_applications_user_id"), table_name="job_applications")
    op.drop_table("job_applications")
