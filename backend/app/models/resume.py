import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class MasterResume(TimestampMixin, Base):
    """Per-user master resume container, isolated from customized resumes."""

    __tablename__ = "master_resumes"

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
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    versions: Mapped[list["MasterResumeVersion"]] = relationship(
        back_populates="master_resume",
        cascade="all, delete-orphan",
        order_by="MasterResumeVersion.version_number.desc()",
    )


class MasterResumeVersion(TimestampMixin, Base):
    """Immutable version history snapshot for a user's master resume."""

    __tablename__ = "master_resume_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    master_resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("master_resumes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="upload",
    )
    change_note: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    file_format: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )
    content_type: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )
    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    file_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    extracted_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    structured_data: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )
    verification_flags: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    parser_provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="local_fallback",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    master_resume: Mapped["MasterResume"] = relationship(back_populates="versions")
