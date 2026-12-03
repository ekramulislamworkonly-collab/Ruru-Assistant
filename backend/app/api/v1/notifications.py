import logging
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.application import JobApplication
from app.models.job import Job
from app.models.notification import NotificationLog, NotificationPreference
from app.models.user import User
from app.schemas.notification import (
    InterviewReminderRequest,
    NotificationLogResponse,
    NotificationPreferencePayload,
    NotificationPreferenceResponse,
    SendTestNotificationRequest,
)
from app.services.notifications.mailer import (
    get_or_create_notification_preferences,
    notify_job_event,
    send_daily_job_discovery_summary,
)

logger = logging.getLogger("ruru.notifications.api")
router = APIRouter(prefix="/notifications", tags=["Email Notifications"])


def _to_preference_response(
    prefs: NotificationPreference,
    user: User,
) -> NotificationPreferenceResponse:
    settings = get_settings()
    smtp_configured = bool(settings.smtp_host and settings.smtp_host.strip())
    return NotificationPreferenceResponse(
        id=prefs.id,
        user_id=prefs.user_id,
        email_enabled=prefs.email_enabled,
        recipient_email=prefs.recipient_email,
        new_relevant_job=prefs.new_relevant_job,
        job_matching_completed=prefs.job_matching_completed,
        customized_resume_generated=prefs.customized_resume_generated,
        application_awaiting_approval=prefs.application_awaiting_approval,
        application_submitted=prefs.application_submitted,
        application_failed=prefs.application_failed,
        interview_reminder=prefs.interview_reminder,
        daily_discovery_summary=prefs.daily_discovery_summary,
        smtp_configured=smtp_configured,
        smtp_host_preview=(
            f"{settings.smtp_host}:{settings.smtp_port}" if smtp_configured else None
        ),
        effective_recipient=(prefs.recipient_email or user.email),
        updated_at=prefs.updated_at,
    )


@router.get("/preferences", response_model=NotificationPreferenceResponse)
def get_notification_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    prefs = get_or_create_notification_preferences(db, current_user.id)
    return _to_preference_response(prefs, current_user)


@router.put("/preferences", response_model=NotificationPreferenceResponse)
def update_notification_preferences(
    payload: NotificationPreferencePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferenceResponse:
    prefs = get_or_create_notification_preferences(db, current_user.id)
    prefs.email_enabled = payload.email_enabled
    prefs.recipient_email = str(payload.recipient_email) if payload.recipient_email else None
    prefs.new_relevant_job = payload.new_relevant_job
    prefs.job_matching_completed = payload.job_matching_completed
    prefs.customized_resume_generated = payload.customized_resume_generated
    prefs.application_awaiting_approval = payload.application_awaiting_approval
    prefs.application_submitted = payload.application_submitted
    prefs.application_failed = payload.application_failed
    prefs.interview_reminder = payload.interview_reminder
    prefs.daily_discovery_summary = payload.daily_discovery_summary

    db.commit()
    db.refresh(prefs)
    return _to_preference_response(prefs, current_user)


@router.get("/history", response_model=list[NotificationLogResponse])
def list_notification_history(
    notification_type: str | None = Query(default=None),
    delivery_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationLogResponse]:
    stmt = select(NotificationLog).where(NotificationLog.user_id == current_user.id)
    if notification_type and notification_type.strip():
        stmt = stmt.where(NotificationLog.notification_type == notification_type.strip())
    if delivery_status and delivery_status.strip():
        stmt = stmt.where(NotificationLog.delivery_status == delivery_status.strip())
    rows = list(
        db.scalars(stmt.order_by(NotificationLog.created_at.desc()).limit(limit))
    )
    return [NotificationLogResponse.model_validate(r) for r in rows]


@router.post("/test", response_model=NotificationLogResponse)
def send_test_notification(
    payload: SendTestNotificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationLogResponse:
    job: Job | None = None
    application: JobApplication | None = None

    if payload.application_id is not None:
        application = db.scalar(
            select(JobApplication).where(
                JobApplication.id == payload.application_id,
                JobApplication.user_id == current_user.id,
            )
        )
        if application is None:
            raise AppException(status_code=404, code="APPLICATION_NOT_FOUND", message="Application not found.")
        job = db.scalar(select(Job).where(Job.id == application.job_id, Job.user_id == current_user.id))
    elif payload.job_id is not None:
        job = db.scalar(select(Job).where(Job.id == payload.job_id, Job.user_id == current_user.id))
        if job is None:
            raise AppException(status_code=404, code="JOB_NOT_FOUND", message="Job not found.")
    else:
        job = db.scalar(
            select(Job)
            .where(Job.user_id == current_user.id)
            .order_by(Job.discovered_at.desc())
        )

    if payload.notification_type == "daily_discovery_summary":
        log = send_daily_job_discovery_summary(
            db,
            user=current_user,
            recipient_override=str(payload.recipient_override) if payload.recipient_override else None,
        )
    else:
        log = notify_job_event(
            db,
            user=current_user,
            notification_type=payload.notification_type,
            job=job,
            application=application,
            extra_note="Test notification triggered from Ruru Notification Center.",
            recipient_override=str(payload.recipient_override) if payload.recipient_override else None,
        )

    return NotificationLogResponse.model_validate(log)


@router.post("/daily-summary", response_model=NotificationLogResponse)
def trigger_daily_summary_notification(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationLogResponse:
    log = send_daily_job_discovery_summary(db, user=current_user)
    return NotificationLogResponse.model_validate(log)


@router.post("/interview-reminder", response_model=NotificationLogResponse)
def send_interview_reminder_notification(
    payload: InterviewReminderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationLogResponse:
    application = db.scalar(
        select(JobApplication).where(
            JobApplication.id == payload.application_id,
            JobApplication.user_id == current_user.id,
        )
    )
    if application is None:
        raise AppException(status_code=404, code="APPLICATION_NOT_FOUND", message="Application not found.")
    job = db.scalar(select(Job).where(Job.id == application.job_id, Job.user_id == current_user.id))

    log = notify_job_event(
        db,
        user=current_user,
        notification_type="interview_reminder",
        job=job,
        application=application,
        relevant_dates={"Interview Date": payload.interview_date},
        extra_note=payload.note or f"Upcoming interview reminder for {job.title if job else 'application'}.",
    )
    return NotificationLogResponse.model_validate(log)
