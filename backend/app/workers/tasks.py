from datetime import datetime, timezone
import logging
import uuid

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.job import JobScanLog
from app.models.job_source import JobSource
from app.models.user import User
from app.services.discovery.engine import is_source_due, scan_single_source
from app.services.notifications.mailer import send_daily_job_discovery_summary
from app.workers.celery_app import celery_app

logger = logging.getLogger("ruru.workers")


@celery_app.task(bind=True, max_retries=3, name="app.workers.tasks.scan_single_source_task")
def scan_single_source_task(self, source_id: str, user_id: str) -> dict[str, str | int]:
    """Background Celery task to scan one job source with exponential backoff retries."""
    db = SessionLocal()
    try:
        source = db.scalar(
            select(JobSource).where(
                JobSource.id == uuid.UUID(source_id),
                JobSource.user_id == uuid.UUID(user_id),
            )
        )
        if source is None:
            return {"status": "skipped", "reason": "source_not_found"}

        try:
            log = scan_single_source(
                db=db,
                source=source,
                current_retry_count=self.request.retries,
                raise_on_transient=True,
            )
            return {
                "status": log.status,
                "jobs_found": log.jobs_found,
                "jobs_created": log.jobs_created,
                "jobs_consolidated": log.jobs_consolidated,
            }
        except Exception as exc:
            if self.request.retries < self.max_retries:
                countdown = min(300, 15 * (2**self.request.retries))
                logger.warning(
                    "Retrying source scan id=%s (attempt %s/%s) in %ss: %s",
                    source_id,
                    self.request.retries + 1,
                    self.max_retries,
                    countdown,
                    exc,
                )
                raise self.retry(exc=exc, countdown=countdown)

            # Final retry exhausted: persist failed scan log and isolate failure
            now = datetime.now(timezone.utc)
            source.connection_status = "error" if source.is_enabled else "disabled"
            source.last_tested_at = now
            source.last_error = str(exc)
            db.add(source)

            failed_log = JobScanLog(
                user_id=source.user_id,
                job_source_id=source.id,
                source_name=source.name,
                source_type=source.source_type,
                status="failed",
                retry_count=self.request.retries,
                jobs_found=0,
                jobs_created=0,
                jobs_consolidated=0,
                error_message=str(exc),
                started_at=now,
                finished_at=now,
            )
            db.add(failed_log)
            db.commit()
            return {"status": "failed", "error": str(exc)}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.dispatch_due_source_scans")
def dispatch_due_source_scans() -> dict[str, int]:
    """Periodic Celery Beat task dispatching isolated scans for sources due per their interval."""
    db = SessionLocal()
    dispatched = 0
    try:
        now = datetime.now(timezone.utc)
        enabled_sources = list(
            db.scalars(select(JobSource).where(JobSource.is_enabled.is_(True)))
        )
        for source in enabled_sources:
            if is_source_due(source, now=now):
                scan_single_source_task.delay(str(source.id), str(source.user_id))
                dispatched += 1
        return {"dispatched": dispatched}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.send_daily_summaries_task")
def send_daily_summaries_task() -> dict[str, int]:
    """Scheduled daily Celery task delivering Job Discovery Summary emails to active users."""
    db = SessionLocal()
    processed = 0
    try:
        users = list(db.scalars(select(User).where(User.is_active.is_(True))))
        for user in users:
            try:
                send_daily_job_discovery_summary(db, user=user)
                processed += 1
            except Exception as exc:
                logger.warning("Daily summary dispatch failed for user_id=%s: %s", user.id, exc)
        return {"processed": processed}
    finally:
        db.close()
