"""create customized resumes tables

Revision ID: 0006_create_customized_resumes
Revises: 0005_create_job_matching
Create Date: 2026-12-03 12:49:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006_create_customized_resumes"
down_revision: Union[str, Sequence[str], None] = "0005_create_job_matching"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customized_resumes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("master_resume_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("active_version_id", sa.Uuid(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["master_resume_version_id"],
            ["master_resume_versions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "job_id", name="uq_customized_resume_user_job"),
    )
    op.create_index(op.f("ix_customized_resumes_user_id"), "customized_resumes", ["user_id"], unique=False)
    op.create_index(op.f("ix_customized_resumes_job_id"), "customized_resumes", ["job_id"], unique=False)
    op.create_index(
        op.f("ix_customized_resumes_master_resume_version_id"),
        "customized_resumes",
        ["master_resume_version_id"],
        unique=False,
    )

    op.create_table(
        "customized_resume_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customized_resume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("master_resume_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("change_note", sa.String(length=255), nullable=True),
        sa.Column("template_name", sa.String(length=50), nullable=False, server_default=sa.text("'ats_classic'")),
        sa.Column("section_order", sa.JSON(), nullable=False),
        sa.Column("target_keywords", sa.JSON(), nullable=False),
        sa.Column("matched_keywords", sa.JSON(), nullable=False),
        sa.Column("ats_notes", sa.JSON(), nullable=False),
        sa.Column("structured_data", sa.JSON(), nullable=False),
        sa.Column("generation_provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
            ["customized_resume_id"],
            ["customized_resumes.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["master_resume_version_id"],
            ["master_resume_versions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_customized_resume_versions_customized_resume_id"),
        "customized_resume_versions",
        ["customized_resume_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customized_resume_versions_user_id"),
        "customized_resume_versions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customized_resume_versions_job_id"),
        "customized_resume_versions",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_customized_resume_versions_master_resume_version_id"),
        "customized_resume_versions",
        ["master_resume_version_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_customized_resume_versions_master_resume_version_id"),
        table_name="customized_resume_versions",
    )
    op.drop_index(
        op.f("ix_customized_resume_versions_job_id"),
        table_name="customized_resume_versions",
    )
    op.drop_index(
        op.f("ix_customized_resume_versions_user_id"),
        table_name="customized_resume_versions",
    )
    op.drop_index(
        op.f("ix_customized_resume_versions_customized_resume_id"),
        table_name="customized_resume_versions",
    )
    op.drop_table("customized_resume_versions")
    op.drop_index(
        op.f("ix_customized_resumes_master_resume_version_id"),
        table_name="customized_resumes",
    )
    op.drop_index(op.f("ix_customized_resumes_job_id"), table_name="customized_resumes")
    op.drop_index(op.f("ix_customized_resumes_user_id"), table_name="customized_resumes")
    op.drop_table("customized_resumes")
