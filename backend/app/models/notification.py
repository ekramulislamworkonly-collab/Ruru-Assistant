from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

NOTIFICATION_TYPES = (
    "new_relevant_job",
    "job_matching_completed",
    "customized_resume_generated",
    "application_awaiting_approval",
    "application_submitted",
    "application_failed",
    "interview_reminder",
    "daily_discovery_summary",
)


class NotificationPreference(TimestampMixin, Base):
    """Per-user configurable email delivery settings and category toggles."""

    __tablename__ = "notification_preferences"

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
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recipient_email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    new_relevant_job: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    job_matching_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    customized_resume_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    application_awaiting_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    application_submitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    application_failed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    interview_reminder: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    daily_discovery_summary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class NotificationLog(TimestampMixin, Base):
    """PostgreSQL audit history of every rendered or delivered email notification."""

    __tablename__ = "notification_logs"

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
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    related_job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    related_application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_applications.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
