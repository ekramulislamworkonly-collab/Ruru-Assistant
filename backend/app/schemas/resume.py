from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_str(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _clean_str_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        stripped = item.strip()
        key = stripped.lower()
        if stripped and key not in seen:
            seen.add(key)
            cleaned.append(stripped)
    return cleaned


class PersonalInformation(BaseModel):
    """Candidate contact and identity fields extracted from a resume."""

    full_name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    phone_number: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=150)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)

    @field_validator(
        "full_name",
        "email",
        "phone_number",
        "location",
        "linkedin_url",
        "github_url",
        "portfolio_url",
        mode="before",
    )
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        return _clean_str(value)


class EducationItem(BaseModel):
    """Single education entry."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    institution: str = Field(default="", max_length=200)
    degree: str | None = Field(default=None, max_length=200)
    field_of_study: str | None = Field(default=None, max_length=200)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    gpa: str | None = Field(default=None, max_length=30)
    location: str | None = Field(default=None, max_length=150)
    highlights: list[str] = Field(default_factory=list)

    @field_validator("highlights", mode="before")
    @classmethod
    def clean_highlights(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class ExperienceItem(BaseModel):
    """Single work experience or internship entry."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    company: str = Field(default="", max_length=200)
    title: str = Field(default="", max_length=200)
    location: str | None = Field(default=None, max_length=150)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    is_current: bool = False
    description: str | None = Field(default=None, max_length=2000)
    highlights: list[str] = Field(default_factory=list)

    @field_validator("highlights", mode="before")
    @classmethod
    def clean_highlights(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class ProjectItem(BaseModel):
    """Single project entry."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = Field(default="", max_length=200)
    role: str | None = Field(default=None, max_length=150)
    tech_stack: list[str] = Field(default_factory=list)
    url: str | None = Field(default=None, max_length=500)
    start_date: str | None = Field(default=None, max_length=50)
    end_date: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=2000)
    highlights: list[str] = Field(default_factory=list)

    @field_validator("tech_stack", "highlights", mode="before")
    @classmethod
    def clean_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class CertificationItem(BaseModel):
    """Single certification entry."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = Field(default="", max_length=200)
    issuer: str | None = Field(default=None, max_length=200)
    issue_date: str | None = Field(default=None, max_length=50)
    expiration_date: str | None = Field(default=None, max_length=50)
    credential_id: str | None = Field(default=None, max_length=150)
    credential_url: str | None = Field(default=None, max_length=500)


class AchievementItem(BaseModel):
    """Single achievement, award, or honor entry."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = Field(default="", max_length=250)
    description: str | None = Field(default=None, max_length=1000)
    date: str | None = Field(default=None, max_length=50)


class VerificationFlag(BaseModel):
    """Flag identifying missing or uncertain extracted resume data for manual review."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    section: str
    field: str | None = None
    severity: Literal["warning", "info"] = "warning"
    message: str
    resolved: bool = False


class StructuredResumeData(BaseModel):
    """Complete structured representation of a master resume."""

    personal_information: PersonalInformation = Field(default_factory=PersonalInformation)
    professional_summary: str | None = Field(default=None, max_length=4000)
    education: list[EducationItem] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    internships: list[ExperienceItem] = Field(default_factory=list)
    work_experience: list[ExperienceItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[AchievementItem] = Field(default_factory=list)

    @field_validator("professional_summary", mode="before")
    @classmethod
    def strip_summary(cls, value: str | None) -> str | None:
        return _clean_str(value)

    @field_validator("technical_skills", "programming_languages", "frameworks", mode="before")
    @classmethod
    def clean_skill_lists(cls, value: list[str] | None) -> list[str]:
        return _clean_str_list(value)


class MasterResumeUpdateRequest(BaseModel):
    """Payload for saving edited master resume sections."""

    structured_data: StructuredResumeData
    verification_flags: list[VerificationFlag] = Field(default_factory=list)
    change_note: str | None = Field(default="Edited master resume sections", max_length=255)


class MasterResumeVersionSummary(BaseModel):
    """Summary item for resume version history."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    source_type: str
    change_note: str | None = None
    original_filename: str
    file_format: str
    file_size_bytes: int
    parser_provider: str
    is_active: bool
    created_at: datetime


class MasterResumeVersionDetail(MasterResumeVersionSummary):
    """Full master resume version including structured sections and verification flags."""

    content_type: str
    file_sha256: str
    extracted_text: str
    structured_data: StructuredResumeData
    verification_flags: list[VerificationFlag]


class MasterResumeStateResponse(BaseModel):
    """Top-level response for the user's master resume workspace."""

    has_master_resume: bool
    master_resume_id: uuid.UUID | None = None
    active_version: MasterResumeVersionDetail | None = None
    versions: list[MasterResumeVersionSummary] = Field(default_factory=list)
