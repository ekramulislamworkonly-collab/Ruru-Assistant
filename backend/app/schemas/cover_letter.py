from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

CoverLetterTone = Literal["professional", "enthusiastic", "concise", "technical"]


class GenerateCoverLetterRequest(BaseModel):
    """Request to generate a job-specific cover letter."""

    job_id: uuid.UUID
    tone: CoverLetterTone = "professional"
    instructions: str | None = Field(default=None, max_length=500)


class RegenerateCoverLetterRequest(BaseModel):
    """Request to regenerate an existing cover letter with updated tone or focus."""

    tone: CoverLetterTone = "professional"
    instructions: str | None = Field(default=None, max_length=500)


class CoverLetterUpdateRequest(BaseModel):
    """Manual edit payload for an existing cover letter."""

    tone: CoverLetterTone = "professional"
    subject_line: str = Field(min_length=3, max_length=300)
    salutation: str = Field(min_length=2, max_length=150)
    body_paragraphs: list[str] = Field(min_length=1, max_length=12)
    closing: str = Field(min_length=2, max_length=150)
    signature: str = Field(min_length=1, max_length=200)
    change_note: str | None = Field(default="Manual edit to cover letter", max_length=255)

    @field_validator("body_paragraphs", mode="before")
    @classmethod
    def clean_paragraphs(cls, value: list[str] | None) -> list[str]:
        if not value:
            return []
        return [p.strip() for p in value if isinstance(p, str) and p.strip()]


class CoverLetterCandidateHeader(BaseModel):
    """Candidate profile header used when previewing and exporting cover letters."""

    full_name: str
    email: str | None = None
    phone_number: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None


class CoverLetterJobInfo(BaseModel):
    """Job metadata associated with a cover letter."""

    id: uuid.UUID
    title: str
    company_name: str
    location: str | None = None
    employment_type: str | None = None
    application_url: str


class CoverLetterVersionSummary(BaseModel):
    """Summary entry in cover letter version history."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cover_letter_id: uuid.UUID
    job_id: uuid.UUID
    master_resume_version_id: uuid.UUID
    version_number: int
    source_type: str
    tone: str
    change_note: str | None = None
    generation_provider: str
    model_name: str
    is_active: bool
    created_at: datetime


class CoverLetterVersionDetail(CoverLetterVersionSummary):
    """Full cover letter version payload."""

    subject_line: str
    salutation: str
    body_paragraphs: list[str] = Field(default_factory=list)
    closing: str
    signature: str
    highlighted_projects: list[str] = Field(default_factory=list)
    highlighted_experience: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)


class CoverLetterDetailResponse(BaseModel):
    """Full workspace state for a job's cover letter."""

    has_cover_letter: bool
    cover_letter_id: uuid.UUID | None = None
    master_resume_version_id: uuid.UUID | None = None
    candidate: CoverLetterCandidateHeader
    job: CoverLetterJobInfo
    active_version: CoverLetterVersionDetail | None = None
    versions: list[CoverLetterVersionSummary] = Field(default_factory=list)


class CoverLetterListItem(BaseModel):
    """Overview row for listing all generated cover letters owned by the user."""

    cover_letter_id: uuid.UUID
    job: CoverLetterJobInfo
    master_resume_version_id: uuid.UUID
    active_version: CoverLetterVersionSummary
