"""create job discovery tables

Revision ID: 0004_create_job_discovery
Revises: 0003_create_job_sources
Create Date: 2026-12-03 12:24:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004_create_job_discovery"
down_revision: Union[str, Sequence[str], None] = "0003_create_job_sources"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("canonical_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("normalized_url", sa.String(length=1000), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("required_skills", sa.JSON(), nullable=False),
        sa.Column("educational_qualifications", sa.String(length=500), nullable=True),
        sa.Column("experience_requirements", sa.String(length=500), nullable=True),
        sa.Column("employment_type", sa.String(length=80), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("salary", sa.String(length=200), nullable=True),
        sa.Column("application_deadline", sa.String(length=120), nullable=True),
        sa.Column("application_url", sa.String(length=1000), nullable=False),
        sa.Column("primary_source_name", sa.String(length=150), nullable=False),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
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
    op.create_index(op.f("ix_jobs_user_id"), "jobs", ["user_id"], unique=False)
    op.create_index(op.f("ix_jobs_canonical_fingerprint"), "jobs", ["canonical_fingerprint"], unique=False)
    op.create_index(op.f("ix_jobs_normalized_url"), "jobs", ["normalized_url"], unique=False)
    op.create_index(op.f("ix_jobs_discovered_at"), "jobs", ["discovered_at"], unique=False)

    op.create_table(
        "job_source_links",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_source_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_name", sa.String(length=150), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("external_job_id", sa.String(length=255), nullable=True),
        sa.Column("original_url", sa.String(length=1000), nullable=False),
        sa.Column("raw_title", sa.String(length=300), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.ForeignKeyConstraint(["job_source_id"], ["job_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "source_name", "original_url", name="uq_job_source_ref"),
    )
    op.create_index(op.f("ix_job_source_links_job_id"), "job_source_links", ["job_id"], unique=False)
    op.create_index(op.f("ix_job_source_links_job_source_id"), "job_source_links", ["job_source_id"], unique=False)
    op.create_index(op.f("ix_job_source_links_user_id"), "job_source_links", ["user_id"], unique=False)

    op.create_table(
        "job_scan_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_source_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_name", sa.String(length=150), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("jobs_found", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("jobs_created", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("jobs_consolidated", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.ForeignKeyConstraint(["job_source_id"], ["job_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_scan_logs_user_id"), "job_scan_logs", ["user_id"], unique=False)
    op.create_index(op.f("ix_job_scan_logs_job_source_id"), "job_scan_logs", ["job_source_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_job_scan_logs_job_source_id"), table_name="job_scan_logs")
    op.drop_index(op.f("ix_job_scan_logs_user_id"), table_name="job_scan_logs")
    op.drop_table("job_scan_logs")
    op.drop_index(op.f("ix_job_source_links_user_id"), table_name="job_source_links")
    op.drop_index(op.f("ix_job_source_links_job_source_id"), table_name="job_source_links")
    op.drop_index(op.f("ix_job_source_links_job_id"), table_name="job_source_links")
    op.drop_table("job_source_links")
    op.drop_index(op.f("ix_jobs_discovered_at"), table_name="jobs")
    op.drop_index(op.f("ix_jobs_normalized_url"), table_name="jobs")
    op.drop_index(op.f("ix_jobs_canonical_fingerprint"), table_name="jobs")
    op.drop_index(op.f("ix_jobs_user_id"), table_name="jobs")
    op.drop_table("jobs")
