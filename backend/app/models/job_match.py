import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class JobMatchingPreference(TimestampMixin, Base):
    """Per-user configurable job matching and filtering preferences."""

    __tablename__ = "job_matching_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    preferred_job_titles: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    preferred_industries: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    preferred_locations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    remote_jobs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    entry_level_positions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    internship_opportunities: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    minimum_match_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maximum_experience_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_preferences: Mapped[str | None] = mapped_column(String(200), nullable=True)
    excluded_companies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class JobMatchAnalysis(TimestampMixin, Base):
    """Persisted AI compatibility analysis comparing a user's master resume and a job."""

    __tablename__ = "job_match_analyses"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "job_id",
            "master_resume_version_id",
            name="uq_job_match_user_job_resume",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    master_resume_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_resume_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resume_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    job_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    overall_score: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    analysis_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    analysis_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
