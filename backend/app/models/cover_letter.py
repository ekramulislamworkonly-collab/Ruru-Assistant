import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class CoverLetter(TimestampMixin, Base):
    """Job-specific personalized cover letter container linked to user, job, and master resume."""

    __tablename__ = "cover_letters"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_cover_letter_user_job"),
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

    versions: Mapped[list["CoverLetterVersion"]] = relationship(
        back_populates="cover_letter",
        cascade="all, delete-orphan",
        order_by="CoverLetterVersion.version_number.desc()",
    )


class CoverLetterVersion(TimestampMixin, Base):
    """Immutable version snapshot of a generated or edited cover letter."""

    __tablename__ = "cover_letter_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    cover_letter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cover_letters.id", ondelete="CASCADE"),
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
    tone: Mapped[str] = mapped_column(String(40), nullable=False, default="professional")
    change_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject_line: Mapped[str] = mapped_column(String(300), nullable=False)
    salutation: Mapped[str] = mapped_column(String(150), nullable=False)
    body_paragraphs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    closing: Mapped[str] = mapped_column(String(150), nullable=False)
    signature: Mapped[str] = mapped_column(String(200), nullable=False)
    highlighted_projects: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    highlighted_experience: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    safety_notes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    generation_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    cover_letter: Mapped["CoverLetter"] = relationship(back_populates="versions")
