from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

NotificationType = Literal[
    "new_relevant_job",
    "job_matching_completed",
    "customized_resume_generated",
    "application_awaiting_approval",
    "application_submitted",
    "application_failed",
    "interview_reminder",
    "daily_discovery_summary",
]


class NotificationPreferencePayload(BaseModel):
    email_enabled: bool = True
    recipient_email: EmailStr | None = None
    new_relevant_job: bool = True
    job_matching_completed: bool = True
    customized_resume_generated: bool = True
    application_awaiting_approval: bool = True
    application_submitted: bool = True
    application_failed: bool = True
    interview_reminder: bool = True
    daily_discovery_summary: bool = True


class NotificationPreferenceResponse(NotificationPreferencePayload):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    smtp_configured: bool = False
    smtp_host_preview: str | None = None
    effective_recipient: str = ""
    updated_at: datetime


class NotificationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    recipient: str
    notification_type: str
    subject: str
    body_text: str
    body_html: str | None = None
    delivery_status: str
    error_message: str | None = None
    related_job_id: uuid.UUID | None = None
    related_application_id: uuid.UUID | None = None
    metadata_json: dict = Field(default_factory=dict)
    sent_at: datetime | None = None
    created_at: datetime


class SendTestNotificationRequest(BaseModel):
    notification_type: NotificationType = "new_relevant_job"
    job_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    recipient_override: EmailStr | None = None


class InterviewReminderRequest(BaseModel):
    application_id: uuid.UUID
    interview_date: str = Field(min_length=2, max_length=200)
    note: str | None = Field(default=None, max_length=500)
