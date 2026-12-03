from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

APPLICATION_STATES = (
    "Discovered",
    "Analyzed",
    "Resume Generated",
    "Awaiting Approval",
    "Ready to Apply",
    "Submitted",
    "Under Review",
    "Interview Scheduled",
    "Rejected",
    "Withdrawn",
    "Failed",
    "Confirmation Pending",
)

TRACKING_STATUSES = (
    "Awaiting Approval",
    "Ready to Apply",
    "Submitted",
    "Under Review",
    "Interview Scheduled",
    "Rejected",
    "Withdrawn",
    "Failed",
)


class JobApplication(TimestampMixin, Base):
    """Prepared, submitted, and tracked job application state, documents, notes, and confirmation telemetry."""

    __tablename__ = "job_applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_job_application_user_job"),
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
    customized_resume_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customized_resume_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    cover_letter_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cover_letter_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        nullable=False,
        default="Discovered",
    )
    adapter_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="manual_fallback",
    )
    target_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    is_test_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    automation_supported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    execution_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    blocked_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)

    detected_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    filled_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    unknown_questions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    legal_declarations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    resume_attached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cover_letter_attached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    match_score_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    confirmation_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    confirmation_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    step_logs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class ApplicationActivityLog(TimestampMixin, Base):
    """Chronological PostgreSQL audit history of all application actions, notes, and status changes."""

    __tablename__ = "application_activity_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_applications.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
