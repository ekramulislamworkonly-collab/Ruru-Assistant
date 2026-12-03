from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.resume import StructuredResumeData

TemplateName = Literal["ats_classic", "ats_modern"]
RegeneratableSection = Literal[
    "professional_summary",
    "skills",
    "work_experience",
    "internships",
    "projects",
]


class GenerateCustomizedResumeRequest(BaseModel):
    """Request to generate a customized resume from the active master resume for a job."""

    job_id: uuid.UUID
    template_name: TemplateName = "ats_classic"
    change_note: str | None = Field(default=None, max_length=255)


class RegenerateSectionRequest(BaseModel):
    """Request to regenerate a single section of an existing customized resume."""

    section: RegeneratableSection
    instructions: str | None = Field(default=None, max_length=500)


class CustomizedResumeUpdateRequest(BaseModel):
    """Manual edit payload for a customized resume."""

    structured_data: StructuredResumeData
    section_order: list[str] = Field(default_factory=list)
    template_name: TemplateName = "ats_classic"
    change_note: str | None = Field(default="Manual edit to customized resume", max_length=255)


class CustomizedResumeVersionSummary(BaseModel):
    """Summary entry in a job-specific customized resume's version history."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customized_resume_id: uuid.UUID
    job_id: uuid.UUID
    master_resume_version_id: uuid.UUID
    version_number: int
    source_type: str
    change_note: str | None = None
    template_name: str
    generation_provider: str
    model_name: str
    is_active: bool
    created_at: datetime


class CustomizedResumeVersionDetail(CustomizedResumeVersionSummary):
    """Full customized resume version payload."""

    section_order: list[str] = Field(default_factory=list)
    target_keywords: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    ats_notes: list[str] = Field(default_factory=list)
    structured_data: StructuredResumeData


class CustomizedResumeJobInfo(BaseModel):
    """Job metadata associated with a customized resume."""

    id: uuid.UUID
    title: str
    company_name: str
    location: str | None = None
    employment_type: str | None = None
    application_url: str


class CustomizedResumeDetailResponse(BaseModel):
    """Full customized resume workspace state for a specific job."""

    has_customized_resume: bool
    customized_resume_id: uuid.UUID | None = None
    master_resume_version_id: uuid.UUID | None = None
    job: CustomizedResumeJobInfo
    active_version: CustomizedResumeVersionDetail | None = None
    versions: list[CustomizedResumeVersionSummary] = Field(default_factory=list)


class CustomizedResumeListItem(BaseModel):
    """Overview row for listing all job-tailored resumes owned by the user."""

    customized_resume_id: uuid.UUID
    job: CustomizedResumeJobInfo
    master_resume_version_id: uuid.UUID
    active_version: CustomizedResumeVersionSummary
