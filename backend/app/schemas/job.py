from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class JobSourceReferenceResponse(BaseModel):
    """Preserved original source link for a discovered or consolidated job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_source_id: uuid.UUID | None = None
    source_name: str
    source_type: str
    external_job_id: str | None = None
    original_url: str
    raw_title: str
    first_seen_at: datetime
    last_seen_at: datetime


class JobResponse(BaseModel):
    """Normalized job listing containing all required extracted fields and source links."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    company_name: str
    description: str
    required_skills: list[str]
    educational_qualifications: str | None = None
    experience_requirements: str | None = None
    employment_type: str | None = None
    location: str | None = None
    salary: str | None = None
    application_deadline: str | None = None
    application_url: str
    primary_source_name: str
    discovered_at: datetime
    last_seen_at: datetime
    source_references: list[JobSourceReferenceResponse] = Field(default_factory=list)


class JobListResponse(BaseModel):
    """Paginated, filterable job discovery response."""

    items: list[JobResponse]
    total: int
    page: int
    page_size: int
    available_sources: list[str] = Field(default_factory=list)
    available_employment_types: list[str] = Field(default_factory=list)


class JobScanLogResponse(BaseModel):
    """Audit record of a single source scan."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_source_id: uuid.UUID | None = None
    source_name: str
    source_type: str
    status: str
    retry_count: int
    jobs_found: int
    jobs_created: int
    jobs_consolidated: int
    error_message: str | None = None
    started_at: datetime
    finished_at: datetime


class JobScanRequest(BaseModel):
    """Optional parameters for triggering a discovery scan."""

    source_id: uuid.UUID | None = None
    mode: Literal["sync", "celery", "auto"] = "sync"


class JobScanTriggerResponse(BaseModel):
    """Result returned after running or queuing a discovery scan."""

    execution_mode: Literal["sync", "celery"]
    queued_count: int
    logs: list[JobScanLogResponse] = Field(default_factory=list)
