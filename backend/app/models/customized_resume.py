import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class CustomizedResume(TimestampMixin, Base):
    """Job-specific customized resume container, strictly separate from MasterResume."""

    __tablename__ = "customized_resumes"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_customized_resume_user_job"),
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
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    versions: Mapped[list["CustomizedResumeVersion"]] = relationship(
        back_populates="customized_resume",
        cascade="all, delete-orphan",
        order_by="CustomizedResumeVersion.version_number.desc()",
    )


class CustomizedResumeVersion(TimestampMixin, Base):
    """Immutable version history snapshot of a job-tailored resume."""

    __tablename__ = "customized_resume_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    customized_resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customized_resumes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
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
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    change_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    template_name: Mapped[str] = mapped_column(String(50), nullable=False, default="ats_classic")
    section_order: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    target_keywords: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    matched_keywords: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ats_notes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    structured_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    generation_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    customized_resume: Mapped["CustomizedResume"] = relationship(back_populates="versions")
