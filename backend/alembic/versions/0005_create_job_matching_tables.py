"""create job matching tables

Revision ID: 0005_create_job_matching
Revises: 0004_create_job_discovery
Create Date: 2026-12-03 12:42:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_create_job_matching"
down_revision: Union[str, Sequence[str], None] = "0004_create_job_discovery"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "job_matching_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("preferred_job_titles", sa.JSON(), nullable=False),
        sa.Column("preferred_industries", sa.JSON(), nullable=False),
        sa.Column("preferred_locations", sa.JSON(), nullable=False),
        sa.Column("remote_jobs", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("entry_level_positions", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("internship_opportunities", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("minimum_match_score", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("maximum_experience_years", sa.Integer(), nullable=True),
        sa.Column("salary_preferences", sa.String(length=200), nullable=True),
        sa.Column("excluded_companies", sa.JSON(), nullable=False),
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
    op.create_index(
        op.f("ix_job_matching_preferences_user_id"),
        "job_matching_preferences",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "job_match_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("master_resume_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_content_hash", sa.String(length=64), nullable=False),
        sa.Column("job_content_hash", sa.String(length=64), nullable=False),
        sa.Column("overall_score", sa.Integer(), nullable=False),
        sa.Column("analysis_data", sa.JSON(), nullable=False),
        sa.Column("analysis_provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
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
        sa.UniqueConstraint(
            "user_id",
            "job_id",
            "master_resume_version_id",
            name="uq_job_match_user_job_resume",
        ),
    )
    op.create_index(op.f("ix_job_match_analyses_user_id"), "job_match_analyses", ["user_id"], unique=False)
    op.create_index(op.f("ix_job_match_analyses_job_id"), "job_match_analyses", ["job_id"], unique=False)
    op.create_index(
        op.f("ix_job_match_analyses_master_resume_version_id"),
        "job_match_analyses",
        ["master_resume_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_job_match_analyses_overall_score"),
        "job_match_analyses",
        ["overall_score"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_job_match_analyses_overall_score"), table_name="job_match_analyses")
    op.drop_index(
        op.f("ix_job_match_analyses_master_resume_version_id"),
        table_name="job_match_analyses",
    )
    op.drop_index(op.f("ix_job_match_analyses_job_id"), table_name="job_match_analyses")
    op.drop_index(op.f("ix_job_match_analyses_user_id"), table_name="job_match_analyses")
    op.drop_table("job_match_analyses")
    op.drop_index(op.f("ix_job_matching_preferences_user_id"), table_name="job_matching_preferences")
    op.drop_table("job_matching_preferences")
