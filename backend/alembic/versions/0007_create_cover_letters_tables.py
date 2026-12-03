"""create cover letters tables

Revision ID: 0007_create_cover_letters
Revises: 0006_create_customized_resumes
Create Date: 2026-12-03 13:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007_create_cover_letters"
down_revision: Union[str, Sequence[str], None] = "0006_create_customized_resumes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cover_letters",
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
        sa.UniqueConstraint("user_id", "job_id", name="uq_cover_letter_user_job"),
    )
    op.create_index(op.f("ix_cover_letters_user_id"), "cover_letters", ["user_id"], unique=False)
    op.create_index(op.f("ix_cover_letters_job_id"), "cover_letters", ["job_id"], unique=False)
    op.create_index(
        op.f("ix_cover_letters_master_resume_version_id"),
        "cover_letters",
        ["master_resume_version_id"],
        unique=False,
    )

    op.create_table(
        "cover_letter_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cover_letter_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("master_resume_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("tone", sa.String(length=40), nullable=False),
        sa.Column("change_note", sa.String(length=255), nullable=True),
        sa.Column("subject_line", sa.String(length=300), nullable=False),
        sa.Column("salutation", sa.String(length=150), nullable=False),
        sa.Column("body_paragraphs", sa.JSON(), nullable=False),
        sa.Column("closing", sa.String(length=150), nullable=False),
        sa.Column("signature", sa.String(length=200), nullable=False),
        sa.Column("highlighted_projects", sa.JSON(), nullable=False),
        sa.Column("highlighted_experience", sa.JSON(), nullable=False),
        sa.Column("safety_notes", sa.JSON(), nullable=False),
        sa.Column("generation_provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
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
        sa.ForeignKeyConstraint(["cover_letter_id"], ["cover_letters.id"], ondelete="CASCADE"),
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
        op.f("ix_cover_letter_versions_cover_letter_id"),
        "cover_letter_versions",
        ["cover_letter_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cover_letter_versions_user_id"),
        "cover_letter_versions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cover_letter_versions_job_id"),
        "cover_letter_versions",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cover_letter_versions_master_resume_version_id"),
        "cover_letter_versions",
        ["master_resume_version_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_cover_letter_versions_master_resume_version_id"), table_name="cover_letter_versions")
    op.drop_index(op.f("ix_cover_letter_versions_job_id"), table_name="cover_letter_versions")
    op.drop_index(op.f("ix_cover_letter_versions_user_id"), table_name="cover_letter_versions")
    op.drop_index(op.f("ix_cover_letter_versions_cover_letter_id"), table_name="cover_letter_versions")
    op.drop_table("cover_letter_versions")

    op.drop_index(op.f("ix_cover_letters_master_resume_version_id"), table_name="cover_letters")
    op.drop_index(op.f("ix_cover_letters_job_id"), table_name="cover_letters")
    op.drop_index(op.f("ix_cover_letters_user_id"), table_name="cover_letters")
    op.drop_table("cover_letters")
