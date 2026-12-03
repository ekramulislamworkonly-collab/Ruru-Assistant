from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
import logging
import smtplib
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application import JobApplication
from app.models.job import Job
from app.models.job_match import JobMatchAnalysis
from app.models.notification import NotificationLog, NotificationPreference
from app.models.user import User
from app.schemas.notification import NotificationType
from app.services.notifications.templates import (
    RenderedEmailContent,
    render_daily_summary_email,
    render_job_notification_email,
)

logger = logging.getLogger("ruru.notifications")


def get_or_create_notification_preferences(
    db: Session,
    user_id: uuid.UUID,
) -> NotificationPreference:
    prefs = db.scalar(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    )
    if prefs is None:
        prefs = NotificationPreference(user_id=user_id)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


def is_notification_category_enabled(
    prefs: NotificationPreference,
    notification_type: NotificationType,
) -> bool:
    if not prefs.email_enabled:
        return False
    return bool(getattr(prefs, notification_type, True))


def _send_via_smtp(
    recipient: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
) -> None:
    """Deliver MIME email using stdlib smtplib configured purely via environment variables."""
    settings = get_settings()
    if not settings.smtp_host:
        raise RuntimeError("SMTP_HOST is not configured.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.email_from_name, settings.email_from_address))
    msg["To"] = recipient
    msg.set_content(body_text)
    if body_html:
        msg.add_alternative(body_html, subtype="html")

    timeout = float(settings.email_timeout_seconds)
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=timeout) as client:
            if settings.smtp_username and settings.smtp_password:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(msg)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout) as client:
        client.ehlo()
        if settings.smtp_use_tls:
            client.starttls()
            client.ehlo()
        if settings.smtp_username and settings.smtp_password:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(msg)


def _deliver_and_log(
    db: Session,
    *,
    user: User,
    prefs: NotificationPreference,
    notification_type: NotificationType,
    rendered: RenderedEmailContent,
    related_job_id: uuid.UUID | None = None,
    related_application_id: uuid.UUID | None = None,
    recipient_override: str | None = None,
) -> NotificationLog:
    settings = get_settings()
    recipient = (recipient_override or prefs.recipient_email or user.email).strip()

    if not is_notification_category_enabled(prefs, notification_type):
        log_row = NotificationLog(
            user_id=user.id,
            recipient=recipient,
            notification_type=notification_type,
            subject=rendered.subject,
            body_text=rendered.body_text,
            body_html=rendered.body_html,
            delivery_status="skipped_disabled",
            error_message=f"Category '{notification_type}' or global email notifications disabled by user.",
            related_job_id=related_job_id,
            related_application_id=related_application_id,
            metadata_json=rendered.metadata_json,
        )
        db.add(log_row)
        db.commit()
        db.refresh(log_row)
        return log_row

    if not settings.smtp_host or not settings.smtp_host.strip():
        log_row = NotificationLog(
            user_id=user.id,
            recipient=recipient,
            notification_type=notification_type,
            subject=rendered.subject,
            body_text=rendered.body_text,
            body_html=rendered.body_html,
            delivery_status="not_configured",
            error_message="SMTP_HOST environment variable is not set; email stored in history without delivery.",
            related_job_id=related_job_id,
            related_application_id=related_application_id,
            metadata_json=rendered.metadata_json,
        )
        db.add(log_row)
        db.commit()
        db.refresh(log_row)
        return log_row

    delivery_status = "sent"
    error_msg: str | None = None
    sent_at: datetime | None = datetime.now(timezone.utc)
    try:
        _send_via_smtp(
            recipient=recipient,
            subject=rendered.subject,
            body_text=rendered.body_text,
            body_html=rendered.body_html,
        )
    except Exception as exc:
        delivery_status = "failed"
        error_msg = str(exc)[:500]
        sent_at = None
        logger.warning(
            "SMTP delivery failed for type=%s recipient=%s: %s",
            notification_type,
            recipient,
            exc,
        )

    log_row = NotificationLog(
        user_id=user.id,
        recipient=recipient,
        notification_type=notification_type,
        subject=rendered.subject,
        body_text=rendered.body_text,
        body_html=rendered.body_html,
        delivery_status=delivery_status,
        error_message=error_msg,
        related_job_id=related_job_id,
        related_application_id=related_application_id,
        metadata_json=rendered.metadata_json,
        sent_at=sent_at,
    )
    db.add(log_row)
    db.commit()
    db.refresh(log_row)
    return log_row


def notify_job_event(
    db: Session,
    *,
    user: User,
    notification_type: NotificationType,
    job: Job | None = None,
    application: JobApplication | None = None,
    match_score: int | None = None,
    extra_note: str | None = None,
    relevant_dates: dict[str, str] | None = None,
    recipient_override: str | None = None,
) -> NotificationLog:
    """Render and send a job/application lifecycle email notification safely."""
    prefs = get_or_create_notification_preferences(db, user.id)

    resolved_score = match_score
    if resolved_score is None and application is not None:
        resolved_score = application.match_score_snapshot
    if resolved_score is None and job is not None:
        resolved_score = db.scalar(
            select(JobMatchAnalysis.overall_score)
            .where(JobMatchAnalysis.user_id == user.id, JobMatchAnalysis.job_id == job.id)
            .order_by(JobMatchAnalysis.updated_at.desc())
        )

    dates: dict[str, str] = dict(relevant_dates or {})
    if job is not None and "Discovered Date" not in dates:
        dates["Discovered Date"] = job.discovered_at.strftime("%Y-%m-%d %H:%M UTC")
    if job is not None and job.application_deadline and "Application Deadline" not in dates:
        dates["Application Deadline"] = job.application_deadline
    if application is not None and application.submitted_at and "Submitted Date" not in dates:
        dates["Submitted Date"] = application.submitted_at.strftime("%Y-%m-%d %H:%M UTC")

    rendered = render_job_notification_email(
        notification_type=notification_type,
        candidate_name=user.full_name or "Candidate",
        company_name=job.company_name if job else "Ruru Sample Company",
        job_title=job.title if job else "Software Engineer (Test Notification)",
        match_score=resolved_score,
        location=job.location if job else "Remote",
        application_url=job.application_url if job else "http://localhost:3000/jobs",
        application_status=application.status if application else ("Discovered" if job else "Test Mode"),
        relevant_dates=dates,
        extra_note=extra_note,
    )

    return _deliver_and_log(
        db,
        user=user,
        prefs=prefs,
        notification_type=notification_type,
        rendered=rendered,
        related_job_id=job.id if job else None,
        related_application_id=application.id if application else None,
        recipient_override=recipient_override,
    )


def send_daily_job_discovery_summary(
    db: Session,
    *,
    user: User,
    lookback_hours: int = 24,
    recipient_override: str | None = None,
) -> NotificationLog:
    """Compile recent discovered jobs and pipeline stats into a Daily Summary email."""
    prefs = get_or_create_notification_preferences(db, user.id)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=lookback_hours)

    recent_jobs = list(
        db.scalars(
            select(Job)
            .where(Job.user_id == user.id, Job.discovered_at >= cutoff)
            .order_by(Job.discovered_at.desc())
            .limit(15)
        )
    )
    if not recent_jobs:
        # Include most recent discovered jobs up to 5 if none within lookback window for digest clarity
        recent_jobs = list(
            db.scalars(
                select(Job)
                .where(Job.user_id == user.id)
                .order_by(Job.discovered_at.desc())
                .limit(5)
            )
        )

    total_discovered_today = int(
        db.scalar(
            select(func.count(Job.id)).where(
                Job.user_id == user.id,
                Job.discovered_at >= cutoff,
            )
        )
        or 0
    )
    total_applications = int(
        db.scalar(select(func.count(JobApplication.id)).where(JobApplication.user_id == user.id))
        or 0
    )
    awaiting_approval_count = int(
        db.scalar(
            select(func.count(JobApplication.id)).where(
                JobApplication.user_id == user.id,
                JobApplication.status == "Awaiting Approval",
            )
        )
        or 0
    )

    jobs_summary: list[dict] = []
    for job in recent_jobs:
        score = db.scalar(
            select(JobMatchAnalysis.overall_score)
            .where(JobMatchAnalysis.user_id == user.id, JobMatchAnalysis.job_id == job.id)
            .order_by(JobMatchAnalysis.updated_at.desc())
        )
        app_status = db.scalar(
            select(JobApplication.status).where(
                JobApplication.user_id == user.id,
                JobApplication.job_id == job.id,
            )
        )
        jobs_summary.append(
            {
                "job_id": str(job.id),
                "company_name": job.company_name,
                "job_title": job.title,
                "match_score": score,
                "location": job.location,
                "application_url": job.application_url,
                "application_status": app_status or "Discovered",
                "discovered_date": job.discovered_at.strftime("%Y-%m-%d %H:%M UTC"),
            }
        )

    rendered = render_daily_summary_email(
        candidate_name=user.full_name or "Candidate",
        summary_date=now.strftime("%Y-%m-%d"),
        jobs_summary=jobs_summary,
        total_discovered_today=total_discovered_today,
        total_applications=total_applications,
        awaiting_approval_count=awaiting_approval_count,
    )

    return _deliver_and_log(
        db,
        user=user,
        prefs=prefs,
        notification_type="daily_discovery_summary",
        rendered=rendered,
        recipient_override=recipient_override,
    )
