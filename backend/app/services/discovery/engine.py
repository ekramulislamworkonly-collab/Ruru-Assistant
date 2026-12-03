from datetime import datetime, timedelta, timezone
import logging
import time
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.job import Job, JobScanLog, JobSourceLink
from app.models.job_source import JobSource
from app.models.user import User
from app.services.discovery.extractor import RawCollectedJob, normalize_collected_job
from app.services.notifications.mailer import notify_job_event
from app.services.sources.base import SourceFetchResult
from app.services.sources.registry import get_source_adapter

logger = logging.getLogger("ruru.discovery")


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def is_source_due(source: JobSource, now: datetime | None = None) -> bool:
    """Return True if an enabled job source has reached its configured monitoring interval."""
    if not source.is_enabled:
        return False
    current = now or datetime.now(timezone.utc)
    last_check = _ensure_utc(source.last_tested_at)
    if last_check is None:
        return True
    return (current - last_check) >= timedelta(minutes=source.monitoring_interval_minutes)


def _merge_skills(existing: list[str] | None, incoming: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for item in [*(existing or []), *incoming]:
        cleaned = str(item).strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            merged.append(cleaned)
    return merged[:30]


def ingest_jobs_for_source(
    db: Session,
    source: JobSource,
    raw_items: list[RawCollectedJob],
) -> tuple[int, int]:
    """Normalize, deduplicate, consolidate, and persist collected jobs preserving source links."""
    now = datetime.now(timezone.utc)
    created_count = 0
    consolidated_count = 0

    for raw in raw_items:
        norm = normalize_collected_job(raw, source_name=source.name)
        if not norm.normalized_url:
            continue

        existing_job = db.scalar(
            select(Job).where(
                Job.user_id == source.user_id,
                or_(
                    Job.normalized_url == norm.normalized_url,
                    Job.canonical_fingerprint == norm.canonical_fingerprint,
                ),
            )
        )

        if existing_job is None:
            job = Job(
                user_id=source.user_id,
                canonical_fingerprint=norm.canonical_fingerprint,
                normalized_url=norm.normalized_url,
                title=norm.title,
                company_name=norm.company_name,
                description=norm.description,
                required_skills=norm.required_skills,
                educational_qualifications=norm.educational_qualifications,
                experience_requirements=norm.experience_requirements,
                employment_type=norm.employment_type,
                location=norm.location,
                salary=norm.salary,
                application_deadline=norm.application_deadline,
                application_url=norm.application_url,
                primary_source_name=source.name,
                discovered_at=norm.discovered_at,
                last_seen_at=now,
            )
            db.add(job)
            db.flush()

            link = JobSourceLink(
                job_id=job.id,
                job_source_id=source.id,
                user_id=source.user_id,
                source_name=source.name,
                source_type=source.source_type,
                external_job_id=raw.external_job_id,
                original_url=norm.application_url,
                raw_title=norm.title,
                first_seen_at=now,
                last_seen_at=now,
            )
            db.add(link)
            created_count += 1
            continue

        # Consolidate duplicate listing: enrich missing metadata and preserve source link
        if len(norm.description) > len(existing_job.description or ""):
            existing_job.description = norm.description
        existing_job.required_skills = _merge_skills(existing_job.required_skills, norm.required_skills)
        existing_job.location = existing_job.location or norm.location
        existing_job.salary = existing_job.salary or norm.salary
        existing_job.employment_type = existing_job.employment_type or norm.employment_type
        existing_job.experience_requirements = (
            existing_job.experience_requirements or norm.experience_requirements
        )
        existing_job.educational_qualifications = (
            existing_job.educational_qualifications or norm.educational_qualifications
        )
        existing_job.application_deadline = (
            existing_job.application_deadline or norm.application_deadline
        )
        existing_job.last_seen_at = now
        db.add(existing_job)

        existing_link = db.scalar(
            select(JobSourceLink).where(
                JobSourceLink.job_id == existing_job.id,
                JobSourceLink.source_name == source.name,
                JobSourceLink.original_url == norm.application_url,
            )
        )
        if existing_link is not None:
            existing_link.last_seen_at = now
            db.add(existing_link)
        else:
            new_link = JobSourceLink(
                job_id=existing_job.id,
                job_source_id=source.id,
                user_id=source.user_id,
                source_name=source.name,
                source_type=source.source_type,
                external_job_id=raw.external_job_id,
                original_url=norm.application_url,
                raw_title=norm.title,
                first_seen_at=now,
                last_seen_at=now,
            )
            db.add(new_link)
            consolidated_count += 1

    return created_count, consolidated_count


def scan_single_source(
    db: Session,
    source: JobSource,
    max_inline_retries: int = 2,
    retry_delay_seconds: float = 0.5,
    current_retry_count: int = 0,
    raise_on_transient: bool = False,
) -> JobScanLog:
    """Scan a single job source safely with retries, isolation, and audit logging."""
    started_at = datetime.now(timezone.utc)
    adapter = get_source_adapter(source.source_type)

    attempts_used = current_retry_count
    fetch_result: SourceFetchResult | None = None
    unexpected_exc: Exception | None = None

    while True:
        try:
            fetch_result = adapter.fetch_jobs(
                url=source.url,
                source_name=source.name,
                config=source.config or {},
                bot_token=source.telegram_bot_token,
            )
        except Exception as exc:
            unexpected_exc = exc
            if raise_on_transient:
                raise
            fetch_result = SourceFetchResult(
                ok=False,
                status="error",
                message=f"Unexpected scan error: {exc.__class__.__name__}: {exc}",
                transient_error=False,
            )
            break

        if fetch_result.ok or not fetch_result.transient_error:
            break

        if raise_on_transient:
            raise RuntimeError(fetch_result.message)

        if attempts_used >= max_inline_retries:
            break

        attempts_used += 1
        if retry_delay_seconds > 0:
            time.sleep(retry_delay_seconds * attempts_used)

    assert fetch_result is not None
    finished_at = datetime.now(timezone.utc)

    created_count = 0
    consolidated_count = 0
    jobs_found = len(fetch_result.items)

    if fetch_result.ok:
        created_count, consolidated_count = ingest_jobs_for_source(db, source, fetch_result.items)
        source.connection_status = "connected"
        source.last_tested_at = finished_at
        source.last_successful_scan_at = finished_at
        source.last_error = None
        log_status = "success"
        error_msg = None
    else:
        source.connection_status = fetch_result.status if source.is_enabled else "disabled"
        source.last_tested_at = finished_at
        source.last_error = fetch_result.message
        log_status = "blocked" if fetch_result.status == "blocked" else "failed"
        error_msg = fetch_result.message
        if unexpected_exc is not None:
            logger.exception("Scan failed unexpectedly for source id=%s", source.id, exc_info=unexpected_exc)
        else:
            logger.warning("Scan failed for source id=%s (%s): %s", source.id, source.name, error_msg)

    db.add(source)

    scan_log = JobScanLog(
        user_id=source.user_id,
        job_source_id=source.id,
        source_name=source.name,
        source_type=source.source_type,
        status=log_status,
        retry_count=attempts_used,
        jobs_found=jobs_found,
        jobs_created=created_count,
        jobs_consolidated=consolidated_count,
        error_message=error_msg,
        started_at=started_at,
        finished_at=finished_at,
    )
    db.add(scan_log)
    db.commit()
    db.refresh(scan_log)

    if created_count > 0:
        try:
            owner = db.scalar(select(User).where(User.id == source.user_id))
            newest_job = db.scalar(
                select(Job)
                .where(Job.user_id == source.user_id)
                .order_by(Job.discovered_at.desc())
            )
            if owner is not None and newest_job is not None:
                notify_job_event(
                    db,
                    user=owner,
                    notification_type="new_relevant_job",
                    job=newest_job,
                    extra_note=f"{created_count} new job(s) discovered from source '{source.name}'.",
                )
        except Exception as exc:
            logger.warning("Non-fatal notification failure on discovery: %s", exc)

    return scan_log


def scan_user_sources(
    db: Session,
    user_id: uuid.UUID,
    source_id: uuid.UUID | None = None,
    retry_delay_seconds: float = 0.5,
) -> list[JobScanLog]:
    """Scan all enabled sources (or one specified source) for a user with fault isolation."""
    stmt = select(JobSource).where(JobSource.user_id == user_id)
    if source_id is not None:
        stmt = stmt.where(JobSource.id == source_id)
    else:
        stmt = stmt.where(JobSource.is_enabled.is_(True))

    sources = list(db.scalars(stmt.order_by(JobSource.created_at.asc())))
    logs: list[JobScanLog] = []

    for source in sources:
        try:
            log = scan_single_source(
                db=db,
                source=source,
                retry_delay_seconds=retry_delay_seconds,
            )
            logs.append(log)
        except Exception as exc:
            # Hard safety net: one source failure never interrupts other sources
            db.rollback()
            now = datetime.now(timezone.utc)
            logger.exception("Isolated unhandled error scanning source id=%s", source.id)
            fallback_log = JobScanLog(
                user_id=user_id,
                job_source_id=source.id,
                source_name=source.name,
                source_type=source.source_type,
                status="failed",
                retry_count=0,
                jobs_found=0,
                jobs_created=0,
                jobs_consolidated=0,
                error_message=f"Source scan error: {exc.__class__.__name__}",
                started_at=now,
                finished_at=now,
            )
            db.add(fallback_log)
            db.commit()
            db.refresh(fallback_log)
            logs.append(fallback_log)

    return logs
