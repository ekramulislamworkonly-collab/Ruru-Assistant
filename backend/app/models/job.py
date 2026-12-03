import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Job(TimestampMixin, Base):
    """Normalized, deduplicated job listing discovered across one or more sources."""

    __tablename__ = "jobs"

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
    canonical_fingerprint: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )
    normalized_url: Mapped[str] = mapped_column(
        String(1000),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )
    company_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    required_skills: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    educational_qualifications: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    experience_requirements: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    employment_type: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )
    location: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )
    salary: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )
    application_deadline: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )
    application_url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )
    primary_source_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )
    discovered_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    last_seen_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    source_links: Mapped[list["JobSourceLink"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="JobSourceLink.first_seen_at.asc()",
    )


class JobSourceLink(TimestampMixin, Base):
    """Preserved original source reference when a job is discovered or consolidated."""

    __tablename__ = "job_source_links"
    __table_args__ = (
        UniqueConstraint("job_id", "source_name", "original_url", name="uq_job_source_ref"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_sources.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )
    external_job_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    original_url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )
    raw_title: Mapped[str] = mapped_column(
        String(300),
        nullable=False,
    )
    first_seen_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    last_seen_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    job: Mapped["Job"] = relationship(back_populates="source_links")


class JobScanLog(TimestampMixin, Base):
    """Execution audit log for each source scan (success, blocked, or failed with retries)."""

    __tablename__ = "job_scan_logs"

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
    job_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_sources.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    source_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    jobs_found: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    jobs_created: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    jobs_consolidated: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    started_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    finished_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
