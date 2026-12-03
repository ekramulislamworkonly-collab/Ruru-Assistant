from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

ApplicationStatus = Literal[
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
]

TrackingStatus = Literal[
    "Awaiting Approval",
    "Ready to Apply",
    "Submitted",
    "Under Review",
    "Interview Scheduled",
    "Rejected",
    "Withdrawn",
    "Failed",
]

MockScenario = Literal[
    "standard",
    "captcha",
    "auth_wall",
    "ambiguous_confirmation",
]


class DetectedFormField(BaseModel):
    name: str
    label: str
    field_type: str
    required: bool = False
    mapped_to: str | None = None
    value_preview: str | None = None
    needs_user_input: bool = False


class UnknownQuestionItem(BaseModel):
    key: str
    label: str
    field_type: str = "text"
    required: bool = True
    options: list[str] = Field(default_factory=list)
    answer: str = ""


class LegalDeclarationItem(BaseModel):
    key: str
    label: str
    required: bool = True
    accepted: bool = False


class ApplicationStepLog(BaseModel):
    step: str
    status: Literal["ok", "warning", "blocked", "error"] = "ok"
    message: str
    timestamp: str


class PrepareApplicationRequest(BaseModel):
    """Request to open/inspect a job URL, detect form fields, and prepare a draft application."""

    job_id: uuid.UUID
    customized_resume_version_id: uuid.UUID | None = None
    cover_letter_version_id: uuid.UUID | None = None
    test_mode: bool = False
    mock_scenario: MockScenario = "standard"


class ApproveApplicationRequest(BaseModel):
    """Explicit user answers, legal declaration sign-offs, and approval confirmation."""

    answers: dict[str, str] = Field(default_factory=dict)
    accepted_legal_keys: list[str] = Field(default_factory=list)
    approve: bool = True


class ManualSubmitRequest(BaseModel):
    """Record a manual user-completed submission with verified confirmation details."""

    confirmation_id: str | None = Field(default=None, max_length=150)
    confirmation_message: str | None = Field(default="Manually submitted by user.", max_length=1000)
    confirmation_url: str | None = Field(default=None, max_length=1000)
    pending_verification: bool = False


class ConfirmPendingApplicationRequest(BaseModel):
    """Verify and finalize a Confirmation Pending application."""

    confirmation_id: str | None = Field(default=None, max_length=150)
    confirmation_message: str = Field(min_length=2, max_length=1000)
    confirmation_url: str | None = Field(default=None, max_length=1000)


class UpdateApplicationStatusRequest(BaseModel):
    """Manual status update request with optional activity note."""

    status: TrackingStatus
    note: str | None = Field(default=None, max_length=500)


class UpdateApplicationNotesRequest(BaseModel):
    """Update notes stored on an application."""

    notes: str | None = Field(default=None, max_length=5000)


class ApplicationActivityLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID
    event_type: str
    from_status: str | None = None
    to_status: str | None = None
    message: str
    details: dict = Field(default_factory=dict)
    created_at: datetime


class ApplicationJobSummary(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    description: str | None = None
    location: str | None = None
    employment_type: str | None = None
    application_url: str
    primary_source_name: str


class ApplicationPipelineCandidate(BaseModel):
    """Snapshot of all discovered jobs and their computed lifecycle stage before/after apply."""

    job: ApplicationJobSummary
    application_id: uuid.UUID | None = None
    computed_stage: ApplicationStatus
    has_match_analysis: bool
    has_customized_resume: bool
    customized_resume_version_id: uuid.UUID | None = None
    has_cover_letter: bool
    cover_letter_version_id: uuid.UUID | None = None
    confirmation_id: str | None = None
    submitted_at: datetime | None = None


class JobApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    job: ApplicationJobSummary
    customized_resume_version_id: uuid.UUID | None = None
    cover_letter_version_id: uuid.UUID | None = None
    status: ApplicationStatus
    adapter_name: str
    target_url: str
    is_test_mode: bool
    automation_supported: bool
    execution_mode: str
    blocked_reason: str | None = None
    detected_fields: list[DetectedFormField] = Field(default_factory=list)
    filled_payload: dict = Field(default_factory=dict)
    unknown_questions: list[UnknownQuestionItem] = Field(default_factory=list)
    legal_declarations: list[LegalDeclarationItem] = Field(default_factory=list)
    resume_attached: bool
    cover_letter_attached: bool
    customized_resume_version_number: int | None = None
    cover_letter_version_number: int | None = None
    match_score: int | None = None
    notes: str | None = None
    user_approved: bool
    approved_at: datetime | None = None
    confirmation_id: str | None = None
    confirmation_message: str | None = None
    confirmation_url: str | None = None
    submitted_at: datetime | None = None
    last_error: str | None = None
    step_logs: list[ApplicationStepLog] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ApplicationAdapterInfo(BaseModel):
    name: str
    label: str
    tested_and_supported: bool
    notes: str


class DashboardStatsResponse(BaseModel):
    """Live database metrics for Dashboard Overview and Application Tracking."""

    discovered_jobs_count: int
    master_resume_versions_count: int
    has_master_resume: bool
    connected_sources_count: int
    enabled_sources_count: int
    match_analyses_count: int
    customized_resumes_count: int
    cover_letters_count: int
    total_applications_count: int
    submitted_applications_count: int
    under_review_count: int
    interview_scheduled_count: int
    awaiting_approval_count: int
    status_breakdown: dict[str, int] = Field(default_factory=dict)

