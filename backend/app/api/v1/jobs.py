import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.db.session import get_db
from app.models.job import Job, JobScanLog
from app.models.job_source import JobSource
from app.models.user import User
from app.schemas.job import (
    JobListResponse,
    JobResponse,
    JobScanLogResponse,
    JobScanRequest,
    JobScanTriggerResponse,
    JobSourceReferenceResponse,
)
from app.services.discovery.engine import scan_user_sources
from app.workers.celery_app import is_redis_broker_reachable
from app.workers.tasks import scan_single_source_task

router = APIRouter(prefix="/jobs", tags=["Job Discovery"])


def _to_job_response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        description=job.description,
        required_skills=list(job.required_skills or []),
        educational_qualifications=job.educational_qualifications,
        experience_requirements=job.experience_requirements,
        employment_type=job.employment_type,
        location=job.location,
        salary=job.salary,
        application_deadline=job.application_deadline,
        application_url=job.application_url,
        primary_source_name=job.primary_source_name,
        discovered_at=job.discovered_at,
        last_seen_at=job.last_seen_at,
        source_references=[
            JobSourceReferenceResponse.model_validate(link) for link in job.source_links
        ],
    )


@router.get(
    "",
    response_model=JobListResponse,
    summary="List, search, sort, and filter discovered jobs",
)
def list_discovered_jobs(
    q: str | None = Query(default=None, max_length=200),
    source_name: str | None = Query(default=None, max_length=150),
    employment_type: str | None = Query(default=None, max_length=80),
    location: str | None = Query(default=None, max_length=150),
    skill: str | None = Query(default=None, max_length=80),
    sort_by: Literal["discovered_at", "title", "company_name"] = Query(default="discovered_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobListResponse:
    """Return paginated, filtered, and sorted discovered jobs owned by the current user."""
    all_jobs = list(
        db.scalars(
            select(Job)
            .options(selectinload(Job.source_links))
            .where(Job.user_id == current_user.id)
        )
    )

    available_sources = sorted(
        {
            link.source_name
            for job in all_jobs
            for link in job.source_links
        }
        | {job.primary_source_name for job in all_jobs}
    )
    available_employment_types = sorted(
        {job.employment_type for job in all_jobs if job.employment_type}
    )

    filtered = all_jobs

    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            job
            for job in filtered
            if needle in job.title.lower()
            or needle in job.company_name.lower()
            or needle in job.description.lower()
            or any(needle in str(s).lower() for s in (job.required_skills or []))
        ]

    if source_name and source_name.strip():
        target_source = source_name.strip().lower()
        filtered = [
            job
            for job in filtered
            if job.primary_source_name.lower() == target_source
            or any(link.source_name.lower() == target_source for link in job.source_links)
        ]

    if employment_type and employment_type.strip():
        target_type = employment_type.strip().lower()
        filtered = [
            job
            for job in filtered
            if (job.employment_type or "").lower() == target_type
        ]

    if location and location.strip():
        loc_needle = location.strip().lower()
        filtered = [
            job
            for job in filtered
            if loc_needle in (job.location or "").lower()
        ]

    if skill and skill.strip():
        skill_needle = skill.strip().lower()
        filtered = [
            job
            for job in filtered
            if any(skill_needle in str(s).lower() for s in (job.required_skills or []))
        ]

    reverse = sort_order == "desc"
    if sort_by == "title":
        filtered.sort(key=lambda j: j.title.lower(), reverse=reverse)
    elif sort_by == "company_name":
        filtered.sort(key=lambda j: j.company_name.lower(), reverse=reverse)
    else:
        filtered.sort(key=lambda j: j.discovered_at, reverse=reverse)

    total = len(filtered)
    start = (page - 1) * page_size
    page_items = filtered[start : start + page_size]

    return JobListResponse(
        items=[_to_job_response(job) for job in page_items],
        total=total,
        page=page,
        page_size=page_size,
        available_sources=available_sources,
        available_employment_types=available_employment_types,
    )


@router.get(
    "/scans/logs",
    response_model=list[JobScanLogResponse],
    summary="List recent job source scan logs",
)
def list_scan_logs(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobScanLogResponse]:
    """Return recent source scan audit logs for the authenticated user."""
    logs = list(
        db.scalars(
            select(JobScanLog)
            .where(JobScanLog.user_id == current_user.id)
            .order_by(JobScanLog.started_at.desc())
            .limit(limit)
        )
    )
    return [JobScanLogResponse.model_validate(log) for log in logs]


@router.post(
    "/scan",
    response_model=JobScanTriggerResponse,
    summary="Trigger job discovery scan across configured sources",
)
def trigger_job_scan(
    payload: JobScanRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobScanTriggerResponse:
    """Run or enqueue discovery scans for enabled user sources (with fault isolation)."""
    req = payload or JobScanRequest()

    if req.source_id is not None:
        owned = db.scalar(
            select(JobSource).where(
                JobSource.id == req.source_id,
                JobSource.user_id == current_user.id,
            )
        )
        if owned is None:
            raise AppException(
                message="Job source not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="job_source_not_found",
            )
        target_sources = [owned]
    else:
        target_sources = list(
            db.scalars(
                select(JobSource).where(
                    JobSource.user_id == current_user.id,
                    JobSource.is_enabled.is_(True),
                )
            )
        )

    use_celery = req.mode == "celery" or (req.mode == "auto" and is_redis_broker_reachable())
    if use_celery:
        if req.mode == "celery" and not is_redis_broker_reachable():
            raise AppException(
                message="Redis broker is not reachable for Celery background execution.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="celery_broker_unavailable",
            )
        for src in target_sources:
            scan_single_source_task.delay(str(src.id), str(current_user.id))
        return JobScanTriggerResponse(
            execution_mode="celery",
            queued_count=len(target_sources),
            logs=[],
        )

    logs = scan_user_sources(
        db=db,
        user_id=current_user.id,
        source_id=req.source_id,
    )
    return JobScanTriggerResponse(
        execution_mode="sync",
        queued_count=len(logs),
        logs=[JobScanLogResponse.model_validate(log) for log in logs],
    )


@router.get(
    "/{job_id}",
    response_model=JobResponse,
    summary="Get full details of a discovered job",
)
def get_discovered_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    """Return a single discovered job and its consolidated source references."""
    job = db.scalar(
        select(Job)
        .options(selectinload(Job.source_links))
        .where(Job.id == job_id, Job.user_id == current_user.id)
    )
    if job is None:
        raise AppException(
            message="Job listing not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="job_not_found",
        )
    return _to_job_response(job)
