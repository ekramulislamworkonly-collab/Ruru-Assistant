import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class JobSource(TimestampMixin, Base):
    """Configured external job source owned by a user."""

    __tablename__ = "job_sources"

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
    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(
        String(40),
        index=True,
        nullable=False,
    )
    monitoring_interval_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    connection_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="untested",
    )
    last_tested_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_successful_scan_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    config: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    # Stored server-side only; never returned directly in API responses.
    telegram_bot_token: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
